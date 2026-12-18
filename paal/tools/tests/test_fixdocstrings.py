"""Tests for the formatter and its CLI. Keep this next to fixdocstrings.py and tokens.py."""
import ast

import pytest

from ...utils import tokens as tks
from ..fixdocstrings import DocstringFixer


##


def _check(src, expected):
    fixer = DocstringFixer(src)
    result = fixer.fix()
    assert result == expected
    ast.parse(result)
    assert fixer.fix() == result
    assert DocstringFixer(result).edits() == []


@pytest.mark.parametrize('eol', ['\n', '\r\n', '\r'])
@pytest.mark.parametrize('indent', ['    ', '\t'])
@pytest.mark.parametrize('prefix', ['', 'r', 'U'])
@pytest.mark.parametrize('extra', [0, 1])
def test_width_includes_prefix_quotes_and_indent(eol, indent, prefix, extra):
    body = 'x' * (120 - 4 - 6 - len(prefix) + extra)
    start = f'def f():{eol}{indent}{prefix}"""'
    end = f'"""{eol}{indent}pass'
    tight = start + body + end
    block = start + eol + indent + body + eol + indent + end
    expected = (block if extra else tight).replace(end, f'"""{eol}{eol}{indent}pass')
    _check(tight, expected)
    _check(block, expected)


def test_nested_docstrings_and_comments():
    src = (
        '#!python\n'
        '"""\n    Module.\n"""\n'
        'class C:\n'
        "    ''' Class. '''\n"
        '    # comment\n'
        '    @decorate\n'
        '    async def f(self):\n'
        '        r"""Path \\n.\n'
        '\n'
        '            Notes:\n'
        '                - detail"""\n'
        '        return """  untouched  """  # end  \n'
    )
    _check(src, (
        '#!python\n'
        '"""Module."""\n'
        'class C:\n'
        "    '''Class.'''\n\n"
        '    # comment\n'
        '    @decorate\n'
        '    async def f(self):\n'
        '        r"""\n'
        '        Path \\n.\n'
        '\n'
        '        Notes:\n'
        '            - detail\n'
        '        """\n\n'
        '        return """  untouched  """  # end  \n'
    ))


def test_preserve_existing_block_and_mixed_endings():
    doc = '    """\r\n    Title.\n\n      - A\r        - B\r\n    """  \r\n'
    _check('class C:\n' + doc + '    pass', 'class C:\n' + doc + '\r\n    pass')


@pytest.mark.parametrize(('before', 'after'), [
    ('"""  """\n    pass', '""""""\n\n    pass'),
    ('"  plain  "\n    pass', '"  plain  "\n\n    pass'),
    ('""" doc """\n', '"""doc"""\n'),
    ('""" doc """', '"""doc"""'),
    ('""" doc """\nC = 2\n', '"""doc"""\n\nC = 2\n'),
    ('""" doc """  # inline\n    pass', '"""doc"""  # inline\n    pass'),
    ('""" doc """; pass', '"""doc"""; pass'),
    ('""" doc """ \n \t \n\n    pass', '"""doc""" \n \t \n\n    pass'),
])
def test_spacing(before, after):
    _check('def f():\n    ' + before, 'def f():\n    ' + after)


@pytest.mark.parametrize('expr', [
    '(""" doc """)',
    '""" word """ "suffix"',
    'f""" {x} """',
    't""" {x} """',
    'b""" bytes """',
    'x = """ data """',
    'pass\n    """ later """',
])
def test_skip_other_expressions(expr):
    src = f'def f():\n    {expr}\n    pass\n'
    _check(src, src)


@pytest.mark.parametrize('body', ['ends in "', 'ends in ""', 'ends in \\'])
def test_collapse_would_close_the_literal_incorrectly(body):
    src = f'def f():\n    r""" {body}   """\n    pass\n'
    _check(src, src.replace('\n    pass', '\n\n    pass'))


@pytest.mark.parametrize('src', ['', '# alone\n', 'def f(\n', '""" open', '""" doc """\nif :\n'])
def test_pass_through(src):
    assert DocstringFixer(src).fix() == src


def test_compose_with_other_edits():
    s = tks.Source('def π():\n    """ docs """\n    return old( 1 )  # old')
    func = s.tree.body[0].body[1].value.func  # type: ignore
    edits = DocstringFixer(s).edits()
    assert len(edits) == 2
    assert s.rewrite([*edits, (func, 'new')]) == 'def π():\n    """docs"""\n\n    return new( 1 )  # old'


##
# CLI


# def _run(*args, data=b'', check=True):
#     return subprocess.run(
#         [sys.executable, '-m', DocstringFixer.__module__, *args],
#         cwd=os.path.dirname(__file__),
#         input=data,
#         capture_output=True,
#         timeout=30,
#         check=check,
#     )
#
#
# @pytest.mark.parametrize('encoding', ['utf-8-sig', 'latin-1'])
# def test_stdin_and_overwrite_preserve_bytes(tmp_path, encoding):
#     cookie = encoding.removesuffix('-sig')
#     data = f'# coding: {cookie}\r\ndef f():\r\n    """ café """\r\n    pass'.encode(encoding)
#     expected = data.replace(b'""" ', b'"""').replace(b' """\r\n', b'"""\r\n\r\n')
#     assert _run('-', data=data).stdout == expected
#     assert _run('-', data=expected).stdout == expected
#
#     path = tmp_path / 'example.py'
#     path.write_bytes(data)
#     assert _run('-W', '--dry-run', path).stderr.startswith(b'Would fix ')
#     assert path.read_bytes() == data
#     assert _run('-W', path).stdout == b''
#     assert path.read_bytes() == expected
#     assert _run('-W', path).stderr == b''
#
#
# def test_paths_exclusions_and_workers(tmp_path):
#     sub = tmp_path / 'sub'
#     sub.mkdir()
#     for name in ('a.py', 'b.py', 'skip.py', 'not_python.txt'):
#         (sub / name).write_bytes(b'""" short """\n')
#     (sub / 'generated.py').write_bytes(b'# generated\n""" short """\n')
#
#     args = ('-x', r'.*/skip\.py$', '-X', r'# generated', tmp_path, sub / 'b.py')
#     expected = ''.join(f'====\n{sub / name}\n====\n"""short"""\n\n' for name in ('a.py', 'b.py')).encode()
#     assert _run(*args).stdout == expected
#     assert _run('-j', '2', *args).stdout == expected
#     assert _run('-j', '-', '-D', *args).stdout.count(b'+"""short"""') == 2
#     assert (sub / 'a.py').read_bytes() == b'""" short """\n'
#
#
# def test_cli_diff_without_final_newline(tmp_path):
#     path = tmp_path / 'example.py'
#     path.write_bytes(b'""" doc """')
#     out = _run('--diff', path).stdout
#     assert b'-""" doc """\n' in out
#     assert b'+"""doc"""\n' in out
#     assert path.read_bytes() == b'""" doc """'
#
#
# def test_cli_reject_mixed_stdin_and_file():
#     assert _run('-', 'example.py', check=False).returncode != 0
