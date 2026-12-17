"""Tests for `paal.tools.magic` and `paal.tools.gitgenerated` (plus lazy `argparse` import hygiene)."""
import os
import os.path
import subprocess
import sys
import typing as ta

from ..gitgenerated import BEGIN_MARKER
from ..gitgenerated import END_MARKER
from ..gitgenerated import render_gitattributes
from ..gitgenerated import update_gitattributes
from ..magic import C_MAGIC_STYLE
from ..magic import PY_MAGIC_STYLE
from ..magic import Magic
from ..magic import compile_magic_style_pat
from ..magic import find_magic
from ..magic import find_magic_files
from ..magic import find_magic_py_modules
from ..magic import json_magic_preparer
from ..magic import py_eval_magic_preparer


##


PY_TEST_FILE = """
# %paal-magic-test

# %paal-magic-test
"bar"

# %paal-magic-test
bar

# %paal-magic-test "foo"

# %paal-magic-test "foo"
"bar"

efg
# %paal-magic-test "foo"
bar

# %paal-magic-2-test "foo"
"bar"

# %paal-magic-test "foo"
# %paal-magic-test "bar"

# %paal-magic-test "foo", "bar"

# %paal-magic-test {"foo": 1, "bar": 2}

# %paal-magic-test {
#     "foo": 1,
#     "bar": 2
# }
}
"""

PY_EXPECTED_MAGICS = [
    Magic(key='@paal-magic-test', file=None, start_line=2, end_line=2, body='', prepared=None),
    Magic(key='@paal-magic-test', file=None, start_line=4, end_line=4, body='', prepared=None),
    Magic(key='@paal-magic-test', file=None, start_line=7, end_line=7, body='', prepared=None),
    Magic(key='@paal-magic-test', file=None, start_line=10, end_line=10, body='"foo"\n', prepared='foo'),
    Magic(key='@paal-magic-test', file=None, start_line=12, end_line=12, body='"foo"\n', prepared='foo'),
    Magic(key='@paal-magic-test', file=None, start_line=16, end_line=16, body='"foo"\n', prepared='foo'),
    Magic(key='@paal-magic-2-test', file=None, start_line=19, end_line=19, body='"foo"\n', prepared='foo'),
    Magic(key='@paal-magic-test', file=None, start_line=22, end_line=22, body='"foo"\n', prepared='foo'),
    Magic(key='@paal-magic-test', file=None, start_line=23, end_line=23, body='"bar"\n', prepared='bar'),
    Magic(
        key='@paal-magic-test', file=None, start_line=25, end_line=25, body='"foo", "bar"\n', prepared=('foo', 'bar'),
    ),
    Magic(
        key='@paal-magic-test',
        file=None,
        start_line=27,
        end_line=27,
        body='{"foo": 1, "bar": 2}\n',
        prepared={'foo': 1, 'bar': 2},
    ),
    Magic(
        key='@paal-magic-test',
        file=None,
        start_line=29,
        end_line=32,
        body='{\n    "foo": 1,\n    "bar": 2\n}\n',
        prepared={'foo': 1, 'bar': 2},
    ),
]


C_TEST_FILE = """
// %paal-magic-test

// %paal-magic-test "foo"
// %paal-magic-test "bar"
abcd

efg
// %paal-magic-test {
//     "foo": 1,
//     "bar": 2
// }
foo

/* %paal-magic-test */

/* %paal-magic-test "foo" */
/* %paal-magic-test "foo"
*/

/* %paal-magic-test "bar" */
bar */

/* %paal-magic-test {
    "foo": 1,
    "bar": 2
} */
bar }

/* %paal-magic-test {
    "foo": 1,
    "bar": 2
}
*/
bar }
"""

C_EXPECTED_MAGICS = [
    Magic(key='@paal-magic-test', file=None, start_line=2, end_line=2, body='', prepared=None),
    Magic(key='@paal-magic-test', file=None, start_line=4, end_line=4, body='"foo"\n', prepared='foo'),
    Magic(key='@paal-magic-test', file=None, start_line=5, end_line=5, body='"bar"\n', prepared='bar'),
    Magic(
        key='@paal-magic-test',
        file=None,
        start_line=9,
        end_line=12,
        body='{\n    "foo": 1,\n    "bar": 2\n}\n',
        prepared={'foo': 1, 'bar': 2},
    ),
    Magic(key='@paal-magic-test', file=None, start_line=15, end_line=15, body='', prepared=None),
    Magic(key='@paal-magic-test', file=None, start_line=17, end_line=17, body='"foo" ', prepared='foo'),
    Magic(key='@paal-magic-test', file=None, start_line=18, end_line=18, body='"foo"\n', prepared='foo'),
    Magic(key='@paal-magic-test', file=None, start_line=21, end_line=21, body='"bar" ', prepared='bar'),
    Magic(
        key='@paal-magic-test',
        file=None,
        start_line=24,
        end_line=27,
        body='{\n    "foo": 1,\n    "bar": 2\n} ',
        prepared={'foo': 1, 'bar': 2},
    ),
    Magic(
        key='@paal-magic-test',
        file=None,
        start_line=30,
        end_line=33,
        body='{\n    "foo": 1,\n    "bar": 2\n}\n',
        prepared={'foo': 1, 'bar': 2},
    ),
]


def test_find_magic_py_c_and_json() -> None:
    py_magics = find_magic(
        PY_MAGIC_STYLE,
        PY_TEST_FILE.replace('%', '@').splitlines(keepends=True),
        preparer=py_eval_magic_preparer,
    )
    assert py_magics == PY_EXPECTED_MAGICS

    c_magics = find_magic(
        C_MAGIC_STYLE,
        C_TEST_FILE.replace('%', '@').splitlines(keepends=True),
        preparer=py_eval_magic_preparer,
    )
    assert c_magics == C_EXPECTED_MAGICS

    json_src = '# %paal-j {"a": 1}\n# %paal-j {\n#   "b": 2\n# }\n'.replace('%', '@')
    json_magics = find_magic(
        PY_MAGIC_STYLE,
        json_src.splitlines(keepends=True),
        preparer=json_magic_preparer,
    )
    assert [m.prepared for m in json_magics] == [{'a': 1}, {'b': 2}]


def test_magic_patterns() -> None:
    p = compile_magic_style_pat(PY_MAGIC_STYLE)
    assert p.match('# @paal-foo')
    assert p.match('# @paal-foo ')
    assert p.match('# @paal-foo {')
    assert not p.match('@paal-foo')
    assert not p.match('# @other-foo')
    assert not p.match('# paal-foo')

    pk = compile_magic_style_pat(PY_MAGIC_STYLE, keys=['@paal-foo', '@paal-bar'])
    assert pk.match('# @paal-foo')
    assert pk.match('# @paal-bar ')
    assert not pk.match('# @paal-foo2')

    pc = compile_magic_style_pat(C_MAGIC_STYLE)
    assert pc.match('// @paal-foo')
    assert pc.match('/* @paal-foo')
    assert not pc.match('/* @other-foo')


def test_find_magic_files_modules_and_gitattributes(tmp_path: ta.Any) -> None:
    root = str(tmp_path)
    src_dir = os.path.join(root, 'pkg')
    os.makedirs(src_dir)
    gen_tag = '# %paal-generated\n'.replace('%', '@')
    c_gen_tag = '// %paal-generated\n'.replace('%', '@')

    with open(os.path.join(src_dir, '__init__.py'), 'w', encoding='utf-8') as f:
        f.write('')
    with open(os.path.join(src_dir, 'a_gen.py'), 'w', encoding='utf-8') as f:
        f.write(gen_tag + 'X = 1\n')
    with open(os.path.join(src_dir, 'hand.py'), 'w', encoding='utf-8') as f:
        f.write('Y = 2\n')
    with open(os.path.join(src_dir, 'native.cc'), 'w', encoding='utf-8') as f:
        f.write(c_gen_tag + 'int f() { return 0; }\n')

    cwd = os.getcwd()
    try:
        os.chdir(root)
        assert list(find_magic_files(PY_MAGIC_STYLE, ['pkg'], keys=['@paal-generated'])) == ['pkg/a_gen.py']
        assert list(find_magic_py_modules(['pkg'], keys=['@paal-generated'])) == ['pkg.a_gen']
        assert list(find_magic_files(C_MAGIC_STYLE, ['pkg'], keys=['@paal-generated'])) == ['pkg/native.cc']

        ga_path = os.path.join(root, '.gitattributes')
        status1, files1 = update_gitattributes(['pkg'], gitattributes_path=ga_path, check_git_dir=False)
        assert status1 == 'created'
        assert files1 == ['pkg/a_gen.py', 'pkg/native.cc']

        # Idempotent and preserves mtime!
        os.utime(ga_path, (1_000_000, 1_000_000))
        status2, _ = update_gitattributes(['pkg'], gitattributes_path=ga_path, check_git_dir=False)
        assert status2 == 'unchanged'
        assert int(os.path.getmtime(ga_path)) == 1_000_000

        # Preserves hand-written rules outside the marker block on update!
        with open(ga_path, 'w', encoding='utf-8') as f:
            f.write('*.png binary\n\n' + render_gitattributes(None, ['pkg/old.py']) + '\n*.svg text\n')

        status3, _ = update_gitattributes(['pkg'], gitattributes_path=ga_path, check_git_dir=False)
        assert status3 == 'updated'
        with open(ga_path, encoding='utf-8') as f:
            updated = f.read()
        assert updated.startswith('*.png binary\n\n' + BEGIN_MARKER)
        assert 'pkg/a_gen.py linguist-generated' in updated
        assert 'pkg/native.cc linguist-generated' in updated
        assert 'pkg/old.py' not in updated
        assert updated.endswith(END_MARKER + '\n\n*.svg text\n')
    finally:
        os.chdir(cwd)


def test_combo_modules_do_not_import_argparse_at_import_time() -> None:
    code = (
        'import sys\n'
        'import paal.tools.magic\n'
        'import paal.tools.gitgenerated\n'
        'import paal.utils.dataclasses.codegen.dumping\n'
        'assert "argparse" not in sys.modules, "argparse was eagerly imported!"\n'
    )
    proc = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
