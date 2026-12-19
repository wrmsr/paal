"""
Comment-embedded magic directive scanner (`@paal-...`) for Python and C/C++ source files.

Re-implements omdev's magic system cleanly in a single native `paal` module (line comments, block comments, multi-line
Python/JSON payloads, file/module discovery, and optional CLI).
"""
import functools
import json
import os
import os.path
import re
import typing as ta

from ..utils import dataclasses as dc


##


MAGIC_KEY_PREFIX = '@paal-'


@dc.dataclass(frozen=True)
class MagicStyle:
    name: str

    exts: frozenset[str] = frozenset()

    key_prefix: str = MAGIC_KEY_PREFIX

    line_prefix: str | None = None
    block_prefix_suffix: tuple[str, str] | None = None


PY_MAGIC_STYLE = MagicStyle(
    name='py',
    exts=frozenset([
        'py',
    ]),
    line_prefix='# ',
)


C_MAGIC_STYLE = MagicStyle(
    name='c',
    exts=frozenset([
        'c',
        'cc',
        'cpp',
        'cu',
        'h',
        'hh',
        'hpp',
    ]),
    line_prefix='// ',
    block_prefix_suffix=('/* ', '*/'),
)


MAGIC_STYLES: ta.Mapping[str, MagicStyle] = frozendict({
    s.name: s
    for s in (
        PY_MAGIC_STYLE,
        C_MAGIC_STYLE,
    )
})


##


@dc.dataclass(frozen=True)
class Magic:
    key: str

    file: str | None

    start_line: int
    end_line: int

    body: str

    prepared: ta.Any


##


class MagicPrepareError(Exception):
    pass


def py_compile_magic_preparer(src: str) -> ta.Any:
    try:
        return compile(f'({src})', '<magic>', 'eval')
    except SyntaxError as e:
        raise MagicPrepareError from e


def py_eval_magic_preparer(src: str) -> ta.Any:
    code = py_compile_magic_preparer(src)
    return eval(code)  # noqa: S307


def json_magic_preparer(src: str) -> ta.Any:
    try:
        return json.loads(src)
    except json.JSONDecodeError as e:
        raise MagicPrepareError from e


##


def compile_magic_style_pat(
        style: MagicStyle,
        *,
        keys: ta.Iterable[str] | None = None,
) -> re.Pattern[str]:
    ps: list[str] = []
    if style.line_prefix is not None:
        ps.append(style.line_prefix)
    if style.block_prefix_suffix is not None:
        ps.append(style.block_prefix_suffix[0])
    if not ps:
        raise ValueError(f'MagicStyle {style.name!r} defines no prefixes')

    ms: list[str] = []
    if keys is not None:
        if isinstance(keys, str):
            raise TypeError(keys)
        for k in keys:
            if not k.startswith(style.key_prefix):
                raise ValueError(f'Key does not start with prefix: {k!r} {style.key_prefix!r}')
            ms.extend(re.escape(p + k) for p in ps)
    else:
        ms = [re.escape(p + style.key_prefix) + r'\S*' for p in ps]
    if not ms:
        raise ValueError('No magic key matchers specified')

    body = '|'.join(f'({m})' for m in ms)
    return re.compile('^(' + body + r')($|(\s.*))')


##


def chop_magic_lines(
        magic_key: str,
        prefix: str,
        lines: ta.Iterable[str],
) -> list[str] | None:
    out: list[str] = []
    for i, line in enumerate(lines):
        if not i:
            if not line.startswith(prefix + magic_key):
                return None
            out.append(line[len(prefix) + len(magic_key) + 1:])
        else:
            if not line.startswith(prefix):
                return None
            out.append(line[len(prefix):])
    return out


def chop_magic_block(
        magic_key: str,
        prefix: str,
        suffix: str,
        lines: ta.Iterable[str],
) -> list[str] | None:
    out: list[str] = []
    for i, line in enumerate(lines):
        if not i:
            if not line.startswith(prefix + magic_key):
                return None
            s = line[len(prefix) + len(magic_key) + 1:]
            if s.rstrip().endswith(suffix):
                out.append(s.rstrip()[:-len(suffix)])
                break
            out.append(s)
        elif line.rstrip().endswith(suffix):
            out.append(line.rstrip()[:-len(suffix)])
            break
        else:
            out.append(line)
    return out


##


def find_magic(
        style: MagicStyle,
        lines: ta.Sequence[str],
        *,
        file: str | None = None,
        preparer: ta.Callable[[str], ta.Any] = py_compile_magic_preparer,
        keys: ta.Container[str] | None = None,
) -> list[Magic]:
    if keys is not None and isinstance(keys, str):
        raise TypeError(keys)

    out: list[Magic] = []

    start = 0
    while start < len(lines):
        start_line = lines[start]

        chopper: ta.Callable[[ta.Iterable[str]], list[str] | None]
        if (
                style.line_prefix is not None and
                start_line.startswith(style.line_prefix + style.key_prefix)
        ):
            key = start_line[len(style.line_prefix):].split()[0]
            chopper = functools.partial(
                chop_magic_lines,
                key,
                style.line_prefix,
            )

        elif (
                style.block_prefix_suffix is not None and
                start_line.startswith(style.block_prefix_suffix[0] + style.key_prefix)
        ):
            key = start_line[len(style.block_prefix_suffix[0]):].split()[0]
            chopper = functools.partial(
                chop_magic_block,
                key,
                *style.block_prefix_suffix,
            )

        else:
            start += 1
            continue

        end = start
        magic: Magic | None = None
        while end < len(lines):
            block_lines = chopper(lines[start:end + 1])
            if block_lines is None:
                raise ValueError(f'Failed to find magic block terminator: {file=} {start=} {end=}')

            block_src = ''.join(block_lines)
            if not block_src:
                prepared = None
            else:
                try:
                    prepared = preparer(block_src)
                except MagicPrepareError:
                    end += 1
                    continue

            magic = Magic(
                key=key,
                file=file,
                start_line=start + 1,
                end_line=end + 1,
                body=block_src,
                prepared=prepared,
            )
            break

        if magic is None:
            raise ValueError(f'Failed to find magic block terminator: {file=} {start=} {end=}')

        if keys is None or key in keys:
            out.append(magic)

        start = end + 1

    return out


##


_DEFAULT_SKIP_DIRS: frozenset[str] = frozenset({
    '__pycache__',
    '.git',
    '.venv',
    '.mypy_cache',
    '.pytest_cache',
    '.ruff_cache',
})


def find_magic_files(
        style: MagicStyle,
        roots: ta.Sequence[str],
        *,
        keys: ta.Iterable[str] | None = None,
        skip_dirs: ta.AbstractSet[str] = _DEFAULT_SKIP_DIRS,
) -> ta.Iterator[str]:
    if isinstance(roots, str):
        raise TypeError(roots)

    pat = compile_magic_style_pat(
        style,
        keys=keys,
    )

    for root in roots:
        for dp, dns, fns in os.walk(root):
            dns[:] = sorted(d for d in dns if d not in skip_dirs)
            for fn in sorted(fns):
                if not any(fn.endswith(f'.{ext}') for ext in style.exts):
                    continue

                fp = os.path.normpath(os.path.join(dp, fn))
                try:
                    with open(fp, encoding='utf-8') as f:
                        src = f.read()
                except UnicodeDecodeError:
                    continue

                if not any(pat.fullmatch(line) for line in src.splitlines()):
                    continue

                yield fp


def find_magic_py_modules(
        roots: ta.Sequence[str],
        *,
        style: MagicStyle = PY_MAGIC_STYLE,
        keys: ta.Iterable[str] | None = None,
        skip_dirs: ta.AbstractSet[str] = _DEFAULT_SKIP_DIRS,
) -> ta.Iterator[str]:
    for fp in find_magic_files(style, roots, keys=keys, skip_dirs=skip_dirs):
        dp = os.path.dirname(fp)
        fn = os.path.basename(fp)

        if fn == '__init__.py':
            yield dp.replace(os.sep, '.')
        elif fn.endswith('.py'):
            yield fp[:-3].replace(os.sep, '.')
        else:
            yield fp


##


def _main(argv: ta.Sequence[str] | None = None) -> int:
    import argparse  # noqa: PLC0415

    parser = argparse.ArgumentParser(prog='python -m paal.tools.dev.magic')
    sub = parser.add_subparsers(dest='command', required=True)

    p_find = sub.add_parser('find', help='Find files or modules containing @paal- magic directives.')
    p_find.add_argument('--style', '-s', choices=sorted(MAGIC_STYLES), default='py')
    p_find.add_argument('--key', '-k', dest='keys', action='append')
    p_find.add_argument('--modules', action='store_true')
    p_find.add_argument('roots', nargs='*')

    ns = parser.parse_args(argv)
    roots = ns.roots or ['paal']
    style = MAGIC_STYLES[ns.style]

    if ns.modules:
        it = find_magic_py_modules(roots, style=style, keys=ns.keys)
    else:
        it = find_magic_files(style, roots, keys=ns.keys)

    for out in it:
        print(out)
    return 0


if __name__ == '__main__':
    raise SystemExit(_main())
