# @paal-precheck-allow-any-unicode
"""Run alongside tokens.py with Python 3.15+ and python -m pytest -q test_tokens.py."""
import ast
import io
import itertools
import tokenize

import pytest

from .. import tokens as tks


##
# Round trips


@pytest.fixture(params=['\n', '\r\n', '\r'], ids=['lf', 'crlf', 'cr'])
def eol(request):
    return request.param


def _check_source(text):
    s = tks.Source(text)
    ts = s.tokens
    assert tks.tokens_to_src(ts) == text
    assert s.rewrite([]) == text
    assert ts[-1].name == 'ENDMARKER'
    for split in (tks.split_lines, tks.split_lines_dense, tks.logical_lines):
        assert tks.join_lines(split(iter(ts))) == text

    # Check each spelling and location independently. A join alone can hide incorrect token boundaries.
    lines = io.StringIO(text, newline='')
    starts = list(itertools.accumulate(map(len, lines), initial=0))
    pos = 0
    for t in ts:
        assert t.start == pos
        assert t.src == text[t.start:t.end] == s.segment(t)
        pos = t.end
        if t.src:
            start = starts[t.line - 1]  # type: ignore
            assert start <= t.start < starts[t.line]  # type: ignore
            assert t.offset == (t.line, len(text[start:t.start].encode()))
    assert pos == len(text)

    for node in ast.walk(s.tree):
        expected = ast.get_source_segment(text, node)
        if expected is None:
            continue
        assert s.segment(node) == expected
        assert s.rewrite([(node, expected)]) == text
        if isinstance(node, ast.Name):
            tok, = s.tokens_for(node)
            assert (tok.name, tok.src) == ('NAME', expected)
            assert tok.offset == (node.lineno, node.col_offset)


@pytest.mark.parametrize('text', [
    '',
    '\t\f  ',
    '# no final newline   ',
    '\r\n \t\n\r\t  ',
    'x = 0x_ff + 1_000e-02j  \t',
    'π = 1;  𐐀 = π  # café\r\n',
    'ℌ𝒆𝓵𝓵𝓸 = 1; e\u0301 = ℌ𝒆𝓵𝓵𝓸',
    'x\f=\f"🫠\x85\u2028\u2029"\f# \u2028\r',
    'if x:\n\tif y:\r\n\t\tpass\r\tz()\nend()',
    'x = 2 \\\r\n \t+ 4 \\\n + 1 \\\r + 3\r\n',
    'x = "a\\\r\nb"; y = "q\\\nz"',
    'x = f"{f"{y!r}":>{width}}"',
    r's = f"\N{LEFT CURLY BRACKET}{{x}}{x}"',
    'lazy import typing as ta\nlazy from somewhere import thing',
])
def test_round_trip(text):
    _check_source(text)


@pytest.mark.parametrize('text', [
    '#!/usr/bin/env python3\n# coding: utf-8\n\n"""doc\n\nstring"""\n',
    'if x:\n\tif y:\n\t\tpass\n\t# tail\n\t ',
    'a = (r"x"  # part one\n     u"𝄞"\n    )\n',
    'def f[T: int](p: T, /, *, x: int = 1) -> T:\n    return p',
    'x = 1 \\\n\t \\\n  + 2  # explanation\n',
    's = """a\n\nβ\n""".strip() + tail  # €\n',
])
def test_line_endings(text, eol):
    _check_source(text.replace('\n', eol))


@pytest.mark.parametrize('prefix', ['f', 't', 'Fr', 'tR'])
@pytest.mark.parametrize('body', [
    'ä{{}}{value}{{text}}😀',
    '{{{{{value:{w}}}}}}',
    'a{{\n}}b\n{value = !r}\n{{}}',
    'ß{{}}{  # inline\n  run(arg)\n}ä',
    'é\\\nÜ{value}🫠',
    '\n🌙{{λ}}\n {obj["key"]!r}\n',
    '{value!s:>{width}.{places}}',
    '{ {"a": 1}["a"] }',
])
def test_interpolation(prefix, body, eol):
    text = prefix + '"""' + body + '"""; z = value # c\n'
    _check_source(text.replace('\n', eol))


@pytest.mark.parametrize('prefix', ['f', 't'])
def test_escaped_braces_belong_to_literal_chunks(prefix):
    s = tks.Source(prefix + '"é{{}}𐐀{{x}}{x}"')
    assert tks.join_toks(t for t in s.tokens if t.name.endswith('_MIDDLE')) == 'é{{}}𐐀{{x}}'
    assert [t.src for t in s.tokens if t.name == 'OP'] == ['{', '}']
    assert s.rewrite((t, 'new') for t in s.tokens if t.name == 'NAME') == prefix + '"é{{}}𐐀{{x}}{new}"'


##
# Token streams


def test_lazy_header_scan():
    it = tks.iter_src_to_tokens('# header\n"""unfinished')
    assert next(it) == tks.Token('COMMENT', '# header', 1, 0, 0)
    with pytest.raises(tokenize.TokenError):
        list(it)


def test_token_edits_without_parsing():
    s = tks.Source('x =\n')
    with pytest.raises(SyntaxError):
        _ = s.tree
    eq = next(t for t in s.tokens if t.src == '=')
    assert s.rewrite([(s.span(eq).after, ' 42')]) == 'x = 42\n'


def test_trivia_and_implicit_newline(eol):
    ts = tks.src_to_tokens(f'if x:{eol}\ty=1  \\{eol}\t + 2\t# ok')
    assert [(t.name, t.src) for t in ts if tks.is_ws(t) or t.name == tks.ESCAPED_NL] == [
        ('UNIMPORTANT_WS', ' '),
        ('NEWLINE', eol),
        ('INDENT', '\t'),
        ('UNIMPORTANT_WS', '  '),
        ('ESCAPED_NL', '\\' + eol),
        ('UNIMPORTANT_WS', '\t '),
        ('UNIMPORTANT_WS', ' '),
        ('UNIMPORTANT_WS', '\t'),
        ('COMMENT', '# ok'),
        ('NEWLINE', ''),
        ('DEDENT', ''),
        ('ENDMARKER', ''),
    ]


def test_logical_lines(eol):
    assert list(tks.logical_lines([])) == []
    lines = ['# header\n', '\n', 'x = (\n    1,  # keep\n    2,\n)\n', 'y = \\\n    x\n', '# tail', '']
    expected = [line.replace('\n', eol) for line in lines]
    groups = list(tks.logical_lines(tks.iter_src_to_tokens(''.join(expected))))
    assert list(map(tks.join_toks, groups)) == expected
    assert [t.name for t in groups[-1]] == ['ENDMARKER']


def test_nested_dedents_share_a_position():
    s = tks.Source('if ta.TYPE_CHECKING:\n    if x:\n        import foo\nrun()\n')
    line = tks.split_lines(s.tokens)[3]
    assert [t.name for t in line[:3]] == ['DEDENT', 'DEDENT', 'NAME']
    assert line[0].start == line[1].start == line[2].start
    assert tks.join_toks(s.tokens_for(s.tree.body[1])) == 'run()'


def test_dense_lines_for_attribute_comments():
    s = tks.Source('class C:\n    """doc\n\nend"""\n    # field\n    é: str = "π"  # inline\n')
    lines = tks.split_lines_dense(s.tokens)
    assert lines[2] == []
    assert tks.split_lines(s.tokens) == [line for line in lines if line]
    field = s.tree.body[0].body[-1]  # type: ignore
    before, current = lines[field.lineno - 2:field.lineno]
    assert [t.src for t in tks.ignore_ws(before, keep={'COMMENT'}, drop_nl=True)] == ['# field']
    assert [t.src for t in current if t.name == 'COMMENT'] == ['# inline']


def test_filter_and_match_prefix():
    ts = tks.src_to_tokens('T = ta.TypeVar(  # first\n    "T", \\\n)  # last\n')
    assert [t.name for t in tks.ignore_ws(ts) if t.name in tks.NON_CODING_TOKENS] == ['NL', 'ESCAPED_NL']
    kept = tks.ignore_ws_(ts, keep={'NL', 'COMMENT'}, drop_nl=True)
    assert [t.src for t in kept if t.name in tks.NON_CODING_TOKENS] == ['# first', '\n', '# last']

    code = tks.ignore_ws_(ts, drop_nl=True)
    pat = [('NAME', None), ('OP', '='), 'ta', (None, '.'), ('NAME', ('TypeVar', 'NewType'))]
    it = iter(code)
    assert tks.match_toks(it, pat)  # type: ignore
    assert next(it).src == '('
    assert not tks.match_toks(code, pat, full=True)  # type: ignore
    assert tks.match_toks(code[:5], pat, full=True)  # type: ignore
    assert not tks.match_toks(code[:4], pat)  # type: ignore
    assert not tks.match_toks(code, [('OP', None)])
    assert not tks.match_toks(code, [('NAME', 'U')])
    with pytest.raises(TypeError):
        list(tks.ignore_ws(ts, keep='COMMENT'))


def test_splice_synthetic_tokens_in_reverse():
    ts = tks.src_to_tokens('x + x  # x')
    for i, t in tks.reversed_enumerate(ts):
        if t.name == 'NAME':
            ts[i:i + 1] = [tks.Token('NAME', 'mod'), tks.Token('OP', '.'), t]
    assert tks.tokens_to_src(ts) == 'mod.x + mod.x  # x'
    with pytest.raises(ValueError):  # noqa
        tks.split_lines_dense(ts)


##
# String helpers


@pytest.mark.parametrize(('prefix', 'quote', 'body'), [
    ('', "'", ''),
    ('Br', '"', r'a\x20b'),
    ('R', '"""', 'line 1\r\nline 2'),
    ('fr', "'''", r'{{x}}\n{y!r}'),
    ('T', '"', '{x:>8}'),
])
def test_literal_spelling(prefix, quote, body):
    quoted = quote + body + quote
    assert tks.parse_string_literal(prefix + quoted) == (prefix, quoted)
    assert tks.split_string_literal(prefix + quoted) == (prefix, quote, body)


@pytest.mark.parametrize('text', ['name', '"missing', "r'''short'"])
def test_invalid_literal(text):
    with pytest.raises(ValueError):  # noqa
        tks.split_string_literal(text)


def test_curly_escape():
    assert tks.curly_escape(r'{x}\N{SNOWMAN}') == r'{{x}}\N{SNOWMAN}'
    assert tks.curly_escape(r'\\N{SNOWMAN}') == r'\\N{{SNOWMAN}}'
    assert tks.curly_escape(r'\N{SNOWMAN}', raw=True) == r'\N{{SNOWMAN}}'


@pytest.mark.parametrize(('text', 'expected'), [
    ('"a" "b"', ['"a"', '"b"']),
    ('(("a" # part\n "b"))', ['"a"', '"b"']),
    ('(r"x" \\\r\n "y")', ['r"x"', '"y"']),
    ('(f"{f"{x}"}" "tail" f"{z:}")', ['f"', '"tail"', 'f"']),
    ('t"{{x}}{x}" t"text"', ['t"', 't"']),
    ('call("arg")', []),
    ('obj[0]("arg")', []),
    ('("a", "b")', []),
    ('("a" + "b")', []),
    ('name', []),
])
def test_rfind_string_parts(text, expected):
    ts = tks.src_to_tokens(text)
    end = next(i for i, t in tks.reversed_enumerate(ts) if t.src)
    assert [ts[i].src for i in tks.rfind_string_parts(ts, end)] == expected


def test_rfind_string_parts_in_slices():
    ts = tks.src_to_tokens('("a" "b").strip()')
    assert tks.rfind_string_parts(ts, 4) == (1, 3)
    assert tks.rfind_string_parts(ts, -1) == ()
    assert tks.rfind_string_parts(ts, len(ts)) == ()
    assert tks.rfind_string_parts([tks.Token('FSTRING_END', '"')], 0) == ()


##
# Source edits


def test_rewrite_only_docstring():
    text = 'def f():\r\n\tR"""old\r\n\tpath\\name"""  # old\r\n\treturn "old"'
    s = tks.Source(text)
    doc = s.tree.body[0].body[0].value  # type: ignore
    prefix, quote, body = tks.split_string_literal(s.segment(doc))
    replacement = prefix + quote + body.replace('old', 'new') + quote
    assert s.rewrite([(doc, replacement)]) == text.replace('old', 'new', 1)


def test_relative_import_preserves_alias_comments_and_indentation():
    text = 'if ta.TYPE_CHECKING:\r\n    from  root.mod import (\n        Foo as Bar,  # reason\n    )\n'
    s = tks.Source(text)
    imp = s.tree.body[0].body[0]  # type: ignore
    ts = tks.ignore_ws_(s.tokens_for(imp), drop_nl=True)
    assert tks.match_toks(ts, ['from', 'root', '.', 'mod', 'import'])
    assert s.rewrite([(s.span(ts[1], ts[3]), '..mod')]) == text.replace('root.mod', '..mod')


def test_remove_multiline_import_and_rewrite_call():
    s = tks.Source('#!python\nfrom local import (\r\n    api,  # inline\r\n)\r\n\r\nok = api( 1 )  # keep')
    imp, stmt = s.tree.body
    out = s.rewrite([
        (stmt.value.args[0], '42'),  # type: ignore
        (s.span(imp, whole_lines=True), ''),
        (stmt.value.func, 'new_api'),  # type: ignore
    ])
    assert out == '#!python\n\r\nok = new_api( 42 )  # keep'


def test_mixed_targets_and_byte_columns():
    s = tks.Source('π = old( "old", old )  # old\r\n')
    call = s.tree.body[0].value  # type: ignore
    func, = s.tokens_for(call.func)
    assert func.start == 4
    assert func.offset == tks.Offset(1, 5)
    assert s.segment(call) == 'old( "old", old )'
    assert s.rewrite([(call.args[1], 'other'), (func, 'replacement')]) == 'π = replacement( "old", other )  # old\r\n'


def test_whole_lines_include_shared_statements():
    s = tks.Source('a=1; b=2  # keep\r\nc=3')
    _, second, last = s.tree.body
    assert s.segment(s.span(second, whole_lines=True)) == 'a=1; b=2  # keep\r\n'
    assert s.segment(s.span(last, whole_lines=True)) == 'c=3'


def test_partial_and_empty_spans():
    s = tks.Source('abcd+ef')
    assert s.segment(tks.Span(1, 6)) == 'bcd+e'
    assert tks.join_toks(s.tokens_for(tks.Span(1, 6))) == 'abcd+ef'
    assert not s.tokens_for(tks.Span(1, 1))
    assert tks.Source('').rewrite([(tks.Span(0, 0), 'pass')]) == 'pass'


def test_adjacent_edits_and_stable_insertions():
    s = tks.Source('a+b')
    a, op, b = tks.ignore_ws_(s.tokens)
    assert s.rewrite([
        (b, 'end'),
        (s.span(b).before, 'z'),
        (s.span(op).after, 'a'),
        (a, 'start'),
        (op, '-'),
        (s.span(a).before, '('),
        (s.span(b).after, ')'),
    ]) == '(start-zaend)'


@pytest.mark.parametrize('other', [tks.Span(1, 4), tks.Span(0, 2), tks.Span(2, 2), tks.Span(2, 3)])
def test_overlapping_edits(other):
    with pytest.raises(ValueError):  # noqa
        tks.Source('abcde').rewrite([(other, 'x'), (tks.Span(1, 4), 'y')])


@pytest.mark.parametrize('target', [
    tks.Span(-1, 0),
    tks.Span(3, 2),
    tks.Span(0, 4),
    tks.Token('NAME', 'a'),
    tks.Source('z+b').tokens[0],
    ast.parse('a+b'),
])
def test_invalid_targets(target):
    with pytest.raises(ValueError):  # noqa
        tks.Source('a+b').rewrite([(target, 'new')])


def test_reversed_range():
    s = tks.Source('a+b')
    with pytest.raises(ValueError):  # noqa
        s.span(s.tokens[1], s.tokens[0])


@pytest.mark.parametrize('text', ['a', 'π', '𐐀'])
def test_invalid_ast_byte_boundary(text):
    node = ast.parse('abc').body[0].value  # type: ignore
    with pytest.raises(ValueError):  # noqa
        tks.Source(text).span(node)


def test_reject_bare_tuple_as_target():
    with pytest.raises(TypeError):
        tks.Source('abc').span((0, 1))  # type: ignore


##
# File encodings


@pytest.mark.parametrize(('encoding', 'name'), [
    ('utf-8', 'π'),
    ('utf-8-sig', 'π'),
    ('latin-1', 'é'),
    ('cp1252', 'œ'),
    ('shift_jis', '友'),
])
def test_rewrite_bytes(encoding, name, eol):
    cookie = encoding.removesuffix('-sig')
    data = f'#!python{eol}# coding: {cookie}{eol}{name} = old(1)  # {name}'.encode(encoding)
    s = tks.Source.from_bytes(data)
    assert s.rewrite_bytes([]) == data
    assert tks.join_toks(s.tokens).encode(s.encoding) == data
    assert s.rewrite_bytes([(s.tree.body[0].value.func, 'longer')]) == data.replace(b'old', b'longer')  # type: ignore


def test_encoding_errors():
    with pytest.raises(SyntaxError):
        tks.Source.from_bytes(b'\xef\xbb\xbf# coding: latin-1\n')
    with pytest.raises(ValueError):  # noqa
        tks.Source.from_bytes(b'# coding: utf-7\ns = "+AEE-"')  # Re-encoding would silently change the spelling.
    s = tks.Source.from_bytes(b'# coding: ascii\nx = 1')
    with pytest.raises(UnicodeEncodeError):
        s.rewrite_bytes([(s.tree.body[0].targets[0], 'π')])  # type: ignore
