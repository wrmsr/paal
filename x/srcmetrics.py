#!/usr/bin/env python3
"""
Source metrics for Paal. Drop this into x/paal_metrics.py and run it.

Uses only the standard library. Counts physical source lines, not statements. The counting rules are deliberately simple
and stable, not an exact clone of cloc: blank lines win; otherwise a line containing any code wins over a comment.
Python uses tokenize for comments and ast for actual docstrings. C-like languages use a lightweight comment/string
scanner (not a full parser).
"""
import argparse
import ast
import dataclasses as dc
import hashlib
import io
import json
import os
import pathlib
import re
import sys
import tokenize


##


_LANGUAGES = {
    '.py': 'Python',
    '.pyi': 'Python',
    '.c': 'C',
    '.cc': 'C++',
    '.cpp': 'C++',
    '.cxx': 'C++',
    '.h': 'C/C++ Header',
    '.hh': 'C/C++ Header',
    '.hpp': 'C/C++ Header',
    '.hxx': 'C/C++ Header',
    '.js': 'JavaScript',
    '.mjs': 'JavaScript',
    '.cjs': 'JavaScript',
    '.css': 'CSS',
    '.html': 'HTML',
    '.htm': 'HTML',
    '.json': 'JSON',
    '.md': 'Markdown',
    '.diff': 'diff',
    '.patch': 'diff',
}

_TEST_DIRS = frozenset([
    'test',
    'tests',
])

_SKIP_DIRS = frozenset([
    '.git',
    '__pycache__',
    '.mypy_cache',
    '.pytest_cache',
    '.ruff_cache',
    '.venv',
])

_GENERATED = re.compile(r'^[ \t]*(?:#|//|/\*)[ \t]*@paal-generated\b', re.M)

# Match quoted literals before comments so strings such as "https://..." do not hide real code. Raw C++ strings are
# recognized too. JS template literals are treated as opaque strings; regex literals and template expressions are not
# fully parsed.
_QUOTED = r'''(?:"(?:\\.|[^"\\
])*"|'(?:\\.|[^'\\
])*')'''
_RAW_CPP = r'R"(?P<delimiter>[^\s()\\]{0,16})\(.*?\)(?P=delimiter)"'
_BLOCK_COMMENT = r'/\*.*?(?:\*/|\Z)'
_LINE_COMMENT = r'//(?:\\\n|[^\n])*'

_C_LIKE = re.compile(
    rf'{_RAW_CPP}|{_QUOTED}|(?P<comment>{_BLOCK_COMMENT}|{_LINE_COMMENT})',
    re.S,
)
_JS_REGEXP = r'(?:(?<=[(=,:;\[!&|?])|(?<=return))\s*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-zA-Z]*'
_JS = re.compile(
    rf'{_JS_REGEXP}|`(?:\\.|[^`\\])*`|{_QUOTED}|(?P<comment>{_BLOCK_COMMENT}|{_LINE_COMMENT})',
    re.S,
)
_CSS = re.compile(rf'{_QUOTED}|(?P<comment>{_BLOCK_COMMENT})', re.S)
_HTML = re.compile(r'(?P<comment><!--.*?(?:-->|\Z))', re.S)


##


@dc.dataclass(frozen=True)
class Lines:
    blank: int
    comment: int
    code: int


@dc.dataclass(frozen=True)
class SourceFile:
    path: str
    language: str
    lines: Lines
    generated: bool


@dc.dataclass
class Stats:
    files: int = 0
    blank: int = 0
    comment: int = 0
    code: int = 0
    generated_files: int = 0
    generated: int = 0

    @property
    def non_generated(self) -> int:
        return self.code - self.generated

    @property
    def physical(self) -> int:
        return self.blank + self.comment + self.code

    def add(self, src: SourceFile) -> None:
        self.files += 1
        self.blank += src.lines.blank
        self.comment += src.lines.comment
        self.code += src.lines.code
        if src.generated:
            self.generated_files += 1
            self.generated += src.lines.code

    def as_dict(self) -> dict:
        return {
            **dc.asdict(self),
            'non_generated': self.non_generated,
            'physical': self.physical,
        }


##


def _lines(src: str) -> list[str]:
    # Unlike splitlines(), this does not split on characters that Python's
    # tokenizer treats as part of a source line (e.g. form feed).
    if not src:
        return []
    return src.removesuffix('\n').split('\n')


def _mask_span(
        lines: list[str],
        start: tuple[int, int],
        end: tuple[int, int],
) -> None:
    # tokenize and ast use one-based row numbers.
    for row in range(start[0], end[0] + 1):
        if not 1 <= row <= len(lines):
            continue
        line = lines[row - 1]
        lo = start[1] if row == start[0] else 0
        hi = end[1] if row == end[0] else len(line)
        hi = min(hi, len(line))
        if hi > lo:
            lines[row - 1] = line[:lo] + ' ' * (hi - lo) + line[hi:]


def _python_code(src: str, warnings: list[str], path: str) -> list[str]:
    original = _lines(src)
    masked = list(original)
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                _mask_span(masked, tok.start, tok.end)
    except (tokenize.TokenError, SyntaxError) as e:
        warnings.append(f'{path}: incomplete tokenization: {e}')

    try:
        tree = ast.parse(src)
    except (SyntaxError, ValueError) as e:
        # Running under an older Python than the package may prevent AST
        # parsing. Comment tokens still count, but docstrings may count as code.
        warnings.append(f'{path}: docstrings not classified: {e}')
        return masked

    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.body:
            continue
        stmt = node.body[0]
        if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Constant):
            continue
        if not isinstance(stmt.value.value, str):
            continue
        # AST columns measure UTF-8 bytes, not characters.
        start = (stmt.lineno, len(original[stmt.lineno - 1].encode('utf-8')[:stmt.col_offset].decode('utf-8')))
        end = (
            stmt.end_lineno,
            len(original[stmt.end_lineno - 1].encode('utf-8')[:stmt.end_col_offset].decode('utf-8')),
        )
        _mask_span(masked, start, end)

    return masked


def count_lines(src: str, lang: str, warnings: list[str], path: str) -> Lines:
    src = src.replace('\r\n', '\n').replace('\r', '\n')
    original = _lines(src)
    if lang == 'Python':
        masked = _python_code(src, warnings, path)
    else:
        pat = {
            'C': _C_LIKE,
            'C++': _C_LIKE,
            'C/C++ Header': _C_LIKE,
            'JavaScript': _JS,
            'CSS': _CSS,
            'HTML': _HTML,
        }.get(lang)
        if pat is not None:
            masked = _lines(pat.sub(
                lambda m: re.sub(r'[^\n]', ' ', m[0]) if m['comment'] is not None else m[0],
                src,
            ))
        else:
            masked = original

    blank = comment = code = 0
    for orig, rest in zip(original, masked, strict=True):
        if not orig.strip():
            blank += 1
        elif not rest.strip():
            comment += 1
        else:
            code += 1

    return Lines(blank, comment, code)


##


def _generated_paths(root: pathlib.Path) -> set[pathlib.Path]:
    # Paal's managed .gitattributes block uses literal filenames. Consult it
    # as well as in-file markers so the generated manifest is also classified.
    for parent in (root, *root.parents):
        attrs = parent / '.gitattributes'
        if attrs.is_file():
            return {
                parent / fields[0]
                for line in attrs.read_text(encoding='utf-8').splitlines()
                if (fields := line.split()) and not line.lstrip().startswith('#')
                and 'linguist-generated' in fields[1:]
            }
    return set()


def scan(
        root: pathlib.Path,
        *,
        exclude_dirs: set[str],
        dedupe: bool,
) -> tuple[list[SourceFile], list[str], int]:
    generated_paths = _generated_paths(root)
    seen: set[tuple[str, bytes]] = set()
    files: list[SourceFile] = []
    warnings: list[str] = []
    duplicates = 0

    # Sorted paths make the duplicate winner (and directory attribution)
    # stable. Never recurse into symlinked directories or read symlinked files.
    paths: list[pathlib.Path] = []
    for dp, dns, fns in os.walk(root):
        dns[:] = sorted(d for d in dns if d not in exclude_dirs)
        paths.extend(pathlib.Path(dp, fn) for fn in fns)

    for path in sorted(paths):
        lang = _LANGUAGES.get(path.suffix.lower())
        if lang is None or path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        try:
            raw = path.read_bytes()
            if not raw or b'\0' in raw:
                continue
            if lang == 'Python':
                encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
            else:
                encoding = 'utf-8-sig'
            src = raw.decode(encoding)
        except (OSError, UnicodeError, SyntaxError) as e:
            warnings.append(f'{rel}: skipped: {e}')
            continue

        generated = path in generated_paths or _GENERATED.search(src) is not None
        if dedupe:
            key = (lang, hashlib.sha256(raw).digest())
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)

        files.append(SourceFile(rel, lang, count_lines(src, lang, warnings, rel), generated))

    return files, warnings, duplicates


def _group(files: list[SourceFile], key) -> dict[str, Stats]:
    groups: dict[str, Stats] = {}
    for src in files:
        groups.setdefault(key(src), Stats()).add(src)
    return dict(sorted(groups.items(), key=lambda kv: (-kv[1].non_generated, kv[0])))


def _generated_kind(src: SourceFile) -> str:
    name = pathlib.PurePosixPath(src.path).name
    if name == '_dataclasses.py':
        return 'dataclasses'
    if name.startswith('_matchers_'):
        return 'matchers'
    return name


def _subsystem(src: SourceFile, depth: int) -> str:
    parts = pathlib.PurePosixPath(src.path).parts[:-1]
    return '/'.join(parts[:depth]) or '(root)'


def _table(title: str, groups: dict[str, Stats]) -> None:
    print(f'\n{title}')
    headers = ('Name', 'Files', 'Blank', 'Comment', 'Code', 'Generated', 'Non-gen')
    width = max(len(headers[0]), *(len(k) for k in groups))
    fmt = '{:<'+str(width)+'}  {:>7}  {:>9}  {:>9}  {:>9}  {:>9}  {:>9}'
    print(fmt.format(*headers))
    print('-' * len(fmt.format(*headers)))
    for k, st in groups.items():
        print(fmt.format(k, *(f'{v:,}' for v in (
            st.files, st.blank, st.comment, st.code, st.generated, st.non_generated,
        ))))


##


def _main() -> None:
    default = pathlib.Path(__file__).resolve().parent.parent / 'paal'
    if not default.is_dir():
        default = pathlib.Path.cwd() / 'paal'

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('root', nargs='?', type=pathlib.Path, default=default)
    parser.add_argument('--include-tests', action='store_true')
    parser.add_argument('--exclude-dir', action='append', default=[], metavar='NAME')
    parser.add_argument('--count-duplicates', action='store_true', help='count identical nonempty files separately')
    parser.add_argument('--depth', type=int, default=1, help='subsystem directory depth (default: 1)')
    parser.add_argument('--top', type=int, default=10, help='number of largest non-generated files (default: 10)')
    parser.add_argument('--json', action='store_true', help='emit machine-readable report including per-file metrics')
    args = parser.parse_args()
    if args.depth < 1 or args.top < 0:
        parser.error('--depth must be positive and --top must be nonnegative')
    root = args.root.resolve()
    if not root.is_dir():
        parser.error(f'not a directory: {root}')

    excluded = set(_SKIP_DIRS) | set(args.exclude_dir)
    if not args.include_tests:
        excluded.update(_TEST_DIRS)

    files, warnings, duplicates = scan(root, exclude_dirs=excluded, dedupe=not args.count_duplicates)
    totals = _group(files, lambda _: 'TOTAL').get('TOTAL', Stats())
    languages = _group(files, lambda f: f.language)
    subsystems = _group(files, lambda f: _subsystem(f, args.depth))
    generated = _group([f for f in files if f.generated], _generated_kind)
    generated = dict(sorted(generated.items(), key=lambda kv: (-kv[1].code, kv[0])))
    largest = sorted((f for f in files if not f.generated), key=lambda f: (-f.lines.code, f.path))[:args.top]
    snapshots = _group([f for f in files if f.path.startswith('pyops/csrc/')], lambda _: 'CPython C snapshots')
    snapshot_code = sum(s.non_generated for s in snapshots.values())

    if args.json:
        dump = lambda g: {k: v.as_dict() for k, v in g.items()}
        print(json.dumps({
            'root': str(root),
            'excluded_dirs': sorted(excluded),
            'duplicates_skipped': duplicates,
            'totals': totals.as_dict(),
            'languages': dump(languages),
            'subsystems': dump(subsystems),
            'generated': dump(generated),
            'non_generated_excluding_cpython_snapshots': totals.non_generated - snapshot_code,
            'largest': [dc.asdict(f) for f in largest],
            'files': [dc.asdict(f) for f in files],
            'warnings': warnings,
        }, indent=2))
    else:
        print(f'Source metrics: {root}')
        print(f'Excluded directories: {", ".join(sorted(excluded))}; duplicate files skipped: {duplicates:,}')
        _table('Languages', {**languages, 'TOTAL': totals})
        print(f'\nPhysical lines: {totals.physical:,}')
        if totals.code:
            print(f'Generated: {totals.generated:,} LOC ({totals.generated / totals.code:.1%}) '
                  f'in {totals.generated_files:,} files')
        if snapshot_code:
            print(f'Non-generated, excluding CPython C snapshots: {totals.non_generated - snapshot_code:,}')
        _table('Subsystems', {**subsystems, 'TOTAL': totals})
        if generated:
            _table('Generated files by kind', generated)
        if largest:
            print('\nLargest non-generated files')
            for f in largest:
                print(f'{f.lines.code:>9,}  {f.path}')

    for warning in warnings:
        print(f'warning: {warning}', file=sys.stderr)


if __name__ == '__main__':
    _main()
