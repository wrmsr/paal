import collections

from .. import clangtidy


##


def test_parse_diagnostics_plain_and_notes():
    sample = '\n'.join([
        '/work/git/paal/_rt/a.cc:10:5: warning: foo bar [bugprone-branch-clone]',
        '   10 |     if (x) {',
        '      |     ^',
        '/work/git/paal/_rt/a.cc:12:5: note: clone 1 starts here',
        '   12 |     } else {',
        '      |     ^',
        '/work/git/paal/_rt/b.hh:22:9: warning: enum too big [performance-enum-size]',
        '   22 | typedef enum {',
        '      |         ^',
        'Suppressed 100 warnings (100 in non-user code).',
        'Use -header-filter=.* to display errors from all non-system headers.',
    ])

    diags, preamble = clangtidy.parse_diagnostics(sample)
    assert preamble == ()
    assert len(diags) == 2
    assert diags[0].path == '/work/git/paal/_rt/a.cc'
    assert diags[0].line == 10
    assert diags[0].col == 5
    assert diags[0].severity == 'warning'
    assert diags[0].check == 'bugprone-branch-clone'
    assert len(diags[0].raw_lines) == 6
    assert diags[1].path == '/work/git/paal/_rt/b.hh'
    assert diags[1].check == 'performance-enum-size'
    assert len(diags[1].raw_lines) == 3


def test_parse_diagnostics_colored_leading_reset():
    sample = '\n'.join([
        (
            '\x1b[1m/work/git/paal/_rt/noted_types.cc:113:7: \x1b[0m\x1b[0;1;35mwarning: '
            '\x1b[0m\x1b[1mempty catch [bugprone-empty-catch]\x1b[0m'
        ),
        '  113 |     } catch (...) {\x1b[0m',
        '      | \x1b[0;1;32m      ^',
        (
            '\x1b[0m\x1b[1m/work/git/paal/_rt/noted_types.cc:183:11: \x1b[0m\x1b[0;1;35mwarning: '
            '\x1b[0m\x1b[1mempty catch [bugprone-empty-catch]\x1b[0m'
        ),
        '  183 |         } catch (...) {\x1b[0m',
        '      | \x1b[0;1;32m          ^',
    ])

    diags, preamble = clangtidy.parse_diagnostics(sample)
    assert preamble == ()
    assert len(diags) == 2
    assert diags[0].line == 113
    assert diags[1].line == 183
    assert not diags[1].raw_lines[0].startswith('\x1b[0m')
    assert diags[0].check == 'bugprone-empty-catch'
    assert diags[1].check == 'bugprone-empty-catch'


def test_filter_stderr_drops_boilerplate_keeps_errors():
    stderr = '\n'.join([
        '4593 warnings generated.',
        'Suppressed 4590 warnings (4590 in non-user code).',
        'Use -header-filter=.* to display errors from all non-system headers.',
        'error: unknown argument: -fbad-flag',
    ])
    assert clangtidy.filter_stderr(stderr) == ('error: unknown argument: -fbad-flag',)


def test_format_summary():
    out = clangtidy.format_summary(
        by_check=collections.Counter({'readability-foo': 3, 'bugprone-bar': 1}),
        by_file=collections.Counter({'paal/_rt/a.cc': 4}),
        n_warnings=4,
        n_errors=0,
        n_files=2,
        elapsed_s=1.25,
    )
    assert 'Summary: 4 warnings, 0 errors across 2 files (1.2s)' in out
    assert '     3  readability-foo' in out
    assert '     1  bugprone-bar' in out
    assert '     4  paal/_rt/a.cc' in out
