import ast
import random

import pytest

from ...stamp_dist import AmbiguousAttrError
from ...stamp_dist import AttrAlreadySetError
from ...stamp_dist import AttrNotFoundError
from ...stamp_dist import SourceAttrSetter
from ...stamp_dist import SourceError
from ...stamp_dist import SourceSyntaxError
from ...stamp_dist import StampError
from ...stamp_dist import StampSpec
from ...stamp_dist import StampSpecError
from ...stamp_dist import UnsupportedAttrValueError
from ...stamp_dist import parse_stamp_spec
from ...stamp_dist import parse_stamp_specs
from ...stamp_dist import render_str_literal


##


AWKWARD_VALUES = [
    '',
    'say "hi"',
    "it's",
    'both \' and "',
    'back\\slash',
    'trailing\\',
    'new\nline',
    'tab\t',
    'ünïcödé ✓ 🎉',
    '\x00\x7f',
    "\\'",
    '\\"',
    "'''",
    '"""',
    '{x}',
    'a=b=c',
    ' spaced ',
    '#notacomment',
]


def set_attr(src, value='v', *, override=False):
    return SourceAttrSetter(override=override).set_attr(src, attr='X', value=value)


@pytest.mark.parametrize(('src', 'expected'), [
    (b'X = None\n', b"X = 'v'\n"),
    (b'X=None#c', b"X='v'#c"),
    (b'X   =   None      # c  \t\n', b"X   =   'v'      # c  \t\n"),
    (b'X: str | None = None  # c\n', b"X: str | None = 'v'  # c\n"),
    (b'X: "str | None" = None\n', b'X: "str | None" = \'v\'\n'),
    (b'X = (None)\n', b"X = ('v')\n"),
    (b'X = None; Y = None\n', b"X = 'v'; Y = None\n"),
    (b'Y = None; X = None # None\n', b"Y = None; X = 'v' # None\n"),
    (b'X = \\\n    None  # c\n', b"X = \\\n    'v'  # c\n"),
    (b'a = 1\r\nX = None  # c\r\nb = 2\r\n', b"a = 1\r\nX = 'v'  # c\r\nb = 2\r\n"),
    (b'a = 1\rX = None\rb = 2\r', b"a = 1\rX = 'v'\rb = 2\r"),
    (b'\xef\xbb\xbfX = None\n', b"\xef\xbb\xbfX = 'v'\n"),
    ("é = 'ü'; X = None  # ñ\n".encode(), "é = 'ü'; X = 'v'  # ñ\n".encode()),
    (b'a = 1\n\x0cX = None\n', b"a = 1\n\x0cX = 'v'\n"),
    (b'# -*- coding: utf-8 -*-\nX = None\n', b"# -*- coding: utf-8 -*-\nX = 'v'\n"),
    (b'if True:\n    X = 1\nX = None\n', b"if True:\n    X = 1\nX = 'v'\n"),
    (b'def f():\n    X = None\nX = None\n', b"def f():\n    X = None\nX = 'v'\n"),
    (b'X = None\nY = X == None\n', b"X = 'v'\nY = X == None\n"),
])
def test_replaces_only_the_none(src, expected):
    result = set_attr(src)

    assert result.old_value is None
    assert result.src == expected


@pytest.mark.parametrize('src', [
    b"X = 'v'  # c\n",
    b'X = "v"  # c\n',
    b'X = "v" \'\'\n',
    b"X = '''v'''\n",
    b"X = r'v'\n",
])
def test_leaves_an_equal_string_alone(src):
    for override in (False, True):
        result = set_attr(src, override=override)

        assert result.old_value == 'v'
        assert result.src == src


def test_refuses_another_string_without_override():
    with pytest.raises(AttrAlreadySetError) as exc_info:
        set_attr(b"X = 'old'\n")

    assert str(exc_info.value) == "X is 'old', not None"
    assert isinstance(exc_info.value, SourceError)
    assert isinstance(exc_info.value, StampError)


@pytest.mark.parametrize(('src', 'old_value', 'value', 'expected'), [
    (b"X = 'old'  # c\n", 'old', 'v', b"X = 'v'  # c\n"),
    (b'X = "old"  # c\n', 'old', 'v', b'X = "v"  # c\n'),
    (b'X = """old"""\n', 'old', 'v', b'X = "v"\n'),
    (b"X = '''old'''\n", 'old', 'v', b"X = 'v'\n"),
    (b'X = \'a\' "b"  # c\n', 'ab', 'v', b"X = 'v'  # c\n"),
    (b'X = "a" \'b\'  # c\n', 'ab', 'v', b'X = "v"  # c\n'),
    (b"X = r'o\\ld'\n", 'o\\ld', 'v', b"X = 'v'\n"),
    (b"X = ''\n", '', "it's", b"X = 'it\\'s'\n"),
    (b'X = ""\n', '', 'say "hi"', b'X = "say \\"hi\\""\n'),
    (b"X = 'old'\n", 'old', '', b"X = ''\n"),
])
def test_override_replaces_a_string_in_its_own_quotes(src, old_value, value, expected):
    result = set_attr(src, value, override=True)

    assert result.old_value == old_value
    assert result.src == expected


@pytest.mark.parametrize('value', AWKWARD_VALUES)
@pytest.mark.parametrize('src', [b'X = None  # c\n', b"X = 'o'  # c\n", b'X = "o"  # c\n'])
def test_awkward_values_read_back(src, value):
    new_src = set_attr(src, value, override=True).src

    [assignment] = ast.parse(new_src.decode()).body
    assert assignment.value.value == value
    assert new_src.startswith(b'X = ')
    assert new_src.endswith(b'  # c\n')
    assert new_src.count(b'\n') == 1


@pytest.mark.parametrize(('src', 'error_type'), [
    (b'Y = None\n', AttrNotFoundError),
    (b'if True:\n    X = None\n', AttrNotFoundError),
    (b'def f():\n    X = None\n', AttrNotFoundError),
    (b'X = None\nX = None\n', AmbiguousAttrError),
    (b"X = None\nX += 'a'\n", AmbiguousAttrError),
    (b'X: str\n', UnsupportedAttrValueError),
    (b'X = Y = None\n', UnsupportedAttrValueError),
    (b'X, Y = None, None\n', UnsupportedAttrValueError),
    (b'X = 1\n', UnsupportedAttrValueError),
    (b'X = True\n', UnsupportedAttrValueError),
    (b"X = b'x'\n", UnsupportedAttrValueError),
    (b"X = f'{1}'\n", UnsupportedAttrValueError),
    (b'X = foo()\n', UnsupportedAttrValueError),
    (b'X = """a\nb"""\n', UnsupportedAttrValueError),
    (b"X = ('a'\n     'b')\n", UnsupportedAttrValueError),
    (b'X = (\n', SourceSyntaxError),
    (b'X = None\n\xff\n', SourceSyntaxError),
])
def test_refuses_anything_but_one_plain_assignment(src, error_type):
    for override in (False, True):
        with pytest.raises(error_type) as exc_info:
            set_attr(src, override=override)

        assert type(exc_info.value) is error_type


def test_render_str_literal_reads_back_in_either_quote():
    assert render_str_literal('x') == "'x'"
    assert render_str_literal('x', quote='"') == '"x"'

    rng = random.Random(1)
    alphabet = 'ab\'"\\\n\t \x00é✓{}#'

    for _ in range(5000):
        value = ''.join(rng.choice(alphabet) for _ in range(rng.randint(0, 8)))

        for quote in ("'", '"'):
            literal = render_str_literal(value, quote=quote)

            assert literal[0] == literal[-1] == quote
            assert '\n' not in literal
            assert ast.literal_eval(literal) == value


def test_parse_stamp_spec_splits_at_the_first_equals():
    assert parse_stamp_spec('a.b:c=d=e') == StampSpec(module='a.b', attr='c', value='d=e')
    assert parse_stamp_spec('a:c=') == StampSpec(module='a', attr='c', value='')
    assert parse_stamp_spec('a:c= "x" ') == StampSpec(module='a', attr='c', value=' "x" ')


@pytest.mark.parametrize('s', [
    '',
    'a.b:c',
    'a.b=x',
    ':a=x',
    'a.:b=x',
    'a..b:c=x',
    'a:1b=x',
    'a:b =x',
    'a-b:c=x',
])
def test_parse_stamp_spec_refuses_malformed_specs(s):
    with pytest.raises(StampSpecError):
        parse_stamp_spec(s)


def test_parse_stamp_specs_dedupes_and_refuses_conflicts():
    assert parse_stamp_specs(['a:c=1', 'a:d=2', 'a:c=1']) == [
        StampSpec(module='a', attr='c', value='1'),
        StampSpec(module='a', attr='d', value='2'),
    ]

    with pytest.raises(StampSpecError):
        parse_stamp_specs(['a:c=1', 'a:c=2'])
