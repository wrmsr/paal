import asyncio
import os
import os.path
import stat
import typing as ta

from ....utils import inject as inj
from ..base import Precheck
from ..base import PrecheckContext
from ..checks.imports import RootRelativeImportPrecheck
from ..checks.imports import TransitiveImportPrecheck
from ..checks.scripts import ScriptPrecheck
from ..main import bind_main


##


def _write_tree(root, files):
    out = {}
    for rel, content in files.items():
        fp = os.path.join(root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, 'w') as f:
            f.write(content)
        out[rel] = fp
    return out


def _run_prechecks(src_roots, pc_cfgs):
    ctx = PrecheckContext(src_roots=src_roots)
    with inj.create_managed_injector(bind_main(ctx, pc_cfgs)) as injector:
        async def run():
            vs = []
            pcs = sorted(
                injector[ta.AbstractSet[Precheck]],
                key=lambda pc: type(pc).__name__,
            )
            for pc in pcs:
                async for v in pc.run():
                    vs.append(v)
            return vs

        return asyncio.run(run())


def test_transitive_import_precheck(tmp_path):
    root = os.path.join(str(tmp_path), 'mypkg')
    _write_tree(root, {
        '__init__.py': (
            'from .bad_mid import X\n'
            'from .sub import Y\n'
            'from .good_leaf import Z\n'
        ),
        'good_leaf.py': (
            'X = 1\n'
            'Z = 3\n'
        ),
        'bad_mid.py': 'from .good_leaf import X\n',
        'sub/__init__.py': 'from .sub2 import Y\n',
        'sub/sub2/__init__.py': 'from .leaf import Y\n',
        'sub/sub2/leaf.py': 'Y = 2\n',
        'caller.py': (
            'from . import X\n'
            'from . import Y\n'
            'from . import Z\n'
            'from .bad_mid import X as X2\n'
            'from .bad_mid import X as X3  # noqa\n'
            'from .bad_mid import X as X4  # noqa: F401\n'
            'def inner():\n'
            '    from .bad_mid import X as X5\n'
            '    return X5\n'
        ),
        'multiline_noqa.py': (
            'from .bad_mid import (  # noqa\n'
            '    X,\n'
            ')\n'
        ),
        'ignored_file.py': (
            '# ruff: noqa\n'
            'from .bad_mid import X\n'
        ),
    })

    vs = _run_prechecks([root], [TransitiveImportPrecheck.Config()])
    msgs = [v.msg for v in vs]

    # __init__.py itself IS flagged for importing through non-__init__ bad_mid,
    # while caller.py importing X from __init__.py is NOT cascade-flagged.
    assert len(msgs) == 5, msgs
    assert any('__init__.py:1: mypkg.bad_mid:X -> mypkg.good_leaf:X' in m for m in msgs)
    assert any('caller.py:4: mypkg.bad_mid:X -> mypkg.good_leaf:X' in m for m in msgs)
    assert any('caller.py:6: mypkg.bad_mid:X -> mypkg.good_leaf:X' in m for m in msgs)
    assert any('caller.py:8: mypkg.bad_mid:X -> mypkg.good_leaf:X' in m for m in msgs)
    assert any('multiline_noqa.py:2: mypkg.bad_mid:X -> mypkg.good_leaf:X' in m for m in msgs)

    # Confirm bare noqa on line 5 and the ruff-ignored header file were skipped.
    assert not any('caller.py:5:' in m for m in msgs)
    assert not any('ignored_file.py' in m for m in msgs)
    assert not any('caller.py:1:' in m for m in msgs)


def test_root_relative_import_precheck(tmp_path):
    root = os.path.join(str(tmp_path), 'mypkg')
    _write_tree(root, {
        '__init__.py': '',
        'a.py': 'V = 1\n',
        'b.py': (
            'import mypkg.a\n'
            'from mypkg.a import V\n'
            'import mypkg  # noqa\n'
            'from .a import V as V2\n'
        ),
    })

    vs = _run_prechecks([root], [RootRelativeImportPrecheck.Config()])
    msgs = [v.msg for v in vs]
    assert len(msgs) == 2, msgs
    assert any('b.py:1:' in m and "'mypkg.a'" in m for m in msgs)
    assert any('b.py:2:' in m and "'mypkg.a'" in m for m in msgs)


def test_script_precheck_with_import_analyzer(tmp_path):
    root = os.path.join(str(tmp_path), 'mypkg')
    fps = _write_tree(root, {
        '__init__.py': '',
        'good_script.py': (
            '#!/usr/bin/env python3\n'
            '# @paal-script\n'
            'import os\n'
            'import sys\n'
            'import paal  # noqa\n'
        ),
        'bad_script.py': (
            '#!/usr/bin/env python3\n'
            '# @paal-script\n'
            'from . import good_script\n'
            'import paal\n'
        ),
    })

    for fp in (fps['good_script.py'], fps['bad_script.py']):
        os.chmod(fp, os.stat(fp).st_mode | stat.S_IXUSR)

    vs = _run_prechecks([root], [ScriptPrecheck.Config()])
    msgs = [v.msg for v in vs]
    assert len(msgs) == 1, msgs
    assert 'bad_script.py has deps:' in msgs[0]
    assert "'paal'" in msgs[0]
    assert "'mypkg'" in msgs[0]
