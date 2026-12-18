"""
Format Python docstrings with the sibling tokens module. Use DocstringFixer(text).fix() or run as a module.

    python -m fixdocstrings - < input.py
    python -m fixdocstrings -D path/to/package
    python -m fixdocstrings -W -j 4 path/to/package

Triple-quoted docstrings with one line of content collapse if they fit in 120 columns. Others get separate
delimiter lines. Leave module spacing alone and separate class and function docstrings from following code.
"""
import argparse
import ast
import concurrent.futures as cf
import dataclasses as dc
import difflib
import io
import multiprocessing as mp
import os.path
import re
import sys
import tokenize
import typing as ta

from ..utils import tokens as tks


##
# Formatting


_EOL = re.compile(r'\r\n?|\n')
_NONBLANK = re.compile(r'[ \t\f]*[^ \t\f\r\n]')


def _format_literal(literal: str, indent: str, eol: str) -> str:
    prefix, quote, body = tks.split_string_literal(literal)
    if len(quote) != 3:
        return literal

    # Keep the individual line endings, including in files with mixed conventions.
    rows = io.StringIO(body, newline='').readlines()
    occupied = [i for i, row in enumerate(rows) if row.strip()]
    lines = rows[occupied[0]:occupied[-1] + 1] if occupied else []
    opening = prefix + quote

    if len(lines) <= 1:
        content = lines[0].strip() if lines else ''
        single = opening + content + quote
        if not content or len((indent + single).replace('\t', '    ')) <= 120:
            # Trimming can join a quote or backslash to the delimiter, even creating two adjacent literals.
            if content.endswith((quote[0], '\\')):
                try:
                    if next(tks.iter_src_to_tokens(single)).src != single:
                        return literal
                except tokenize.TokenError:
                    return literal
            return single

    if body.startswith(('\n', '\r')):
        opening += rows[0]
    else:
        opening += eol
        margin = min((len(s) - len(s.lstrip()) for s in lines[1:] if s.strip()), default=0)
        head = lines[0].rstrip('\r\n')
        lines[0] = indent + head.strip() + lines[0][len(head):]
        for i in range(1, len(lines)):
            line = lines[i]
            lines[i] = indent + line[margin:] if line.strip() else line.lstrip(' \t\f')

    if not lines[-1].endswith(('\r', '\n')):
        lines.append(eol)
    return opening + ''.join(lines) + indent + quote


class DocstringFixer:
    """Format standalone docstring literals. Parenthesized and concatenated expressions are left intact."""

    def __init__(self, src: str | tks.Source) -> None:
        super().__init__()

        self._source = tks.Source(src) if isinstance(src, str) else src

    def _iter_edits(self) -> ta.Iterator[tks.Edit]:
        source = self._source
        text = source.text
        default_eol = m[0] if (m := _EOL.search(text)) else '\n'
        for node in ast.walk(source.tree):
            if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if ast.get_docstring(node, clean=False) is None:
                continue

            # The complete statement must be one literal. Never rewrite just part of a concatenation.
            ts = source.tokens_for(node.body[0])
            if len(ts) != 1 or ts[0].name != 'STRING':
                continue
            tok = ts[0]
            line = source.span(tok, whole_lines=True)
            before = text[line.start:tok.start]
            indent = before[len(before.rstrip(' \t\f')):]
            tail = text[tok.end:line.end]
            eol = m[0] if (m := _EOL.search(tail)) else default_eol

            replacement = _format_literal(tok.src, indent, eol)
            if replacement != tok.src:
                yield tok, replacement

            if not isinstance(node, ast.Module) and not tail.strip() and _NONBLANK.match(text, line.end):
                yield line.after, eol

    def edits(self) -> list[tks.Edit]:
        """Return disjoint edits against the input snapshot. Unparseable sources pass through unchanged."""

        try:
            return list(self._iter_edits())
        except (SyntaxError, tokenize.TokenError, ValueError):
            return []

    def fix(self) -> str:
        return self._source.rewrite(self.edits())


##
# Files


def _diff(original: str, fixed: str) -> str:
    lines = difflib.unified_diff(
        io.StringIO(original, newline='').readlines(),
        io.StringIO(fixed, newline='').readlines(),
    )
    return ''.join(line if line.endswith(('\r', '\n')) else line + '\n\\ No newline at end of file\n' for line in lines)


@dc.dataclass(frozen=True, kw_only=True)
class _Runner:
    print_diff: bool = False
    overwrite: bool = False
    dry_run: bool = False
    num_workers: int = 0
    exclude_file_pats: ta.Sequence[re.Pattern[str]] = ()
    exclude_src_pats: ta.Sequence[re.Pattern[str]] = ()

    def _paths(self, roots: ta.Iterable[str]) -> list[str]:
        paths = set()
        for root in roots:
            if os.path.isfile(root):
                paths.add(root)
            elif os.path.isdir(root):
                for directory, _, names in os.walk(root):
                    paths.update(os.path.join(directory, name) for name in names if name.endswith('.py'))
            else:
                raise FileNotFoundError(root)
        return sorted(p for p in paths if not any(x.match(p) for x in self.exclude_file_pats))

    def _process(self, path: str) -> tuple[str, str, str] | None:
        with open(path, 'rb') as f:
            source = tks.Source.from_bytes(f.read())
        if any(x.search(source.text) for x in self.exclude_src_pats):
            return None

        fixed = DocstringFixer(source).fix()
        if fixed == source.text:
            return None
        return source.text, fixed, source.encoding

    def _report(self, path: str, result: tuple[str, str, str] | None) -> None:
        if result is None:
            return

        original, fixed, encoding = result
        if not self.overwrite:
            print('====', path, '====', _diff(original, fixed) if self.print_diff else fixed, sep='\n')

        elif self.dry_run:
            print(f'Would fix {path}', file=sys.stderr)

        else:
            data = fixed.encode(encoding)
            with open(path, 'r+b') as f:
                if f.read() != original.encode(encoding):
                    raise RuntimeError('File changed during formatting', path)
                print(f'Fixing {path}', file=sys.stderr)
                f.seek(0)
                f.write(data)
                f.truncate()

    def run(self, roots: ta.Iterable[str]) -> None:
        paths = self._paths(roots)
        if self.num_workers > 0 and paths:
            workers = min(self.num_workers, len(paths))
            with cf.ProcessPoolExecutor(workers, mp_context=mp.get_context('spawn')) as pool:
                results = pool.map(self._process, paths, buffersize=2 * workers)
                for path, result in zip(paths, results, strict=True):
                    self._report(path, result)
        else:
            for path in paths:
                self._report(path, self._process(path))


##


def _workers(value: str) -> int:
    if value == '-':
        return os.process_cpu_count() or 1
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError(value)
    return n


def _main() -> None:
    parser = argparse.ArgumentParser(description='Format Python docstrings. By default print changed files.')
    parser.add_argument('src', nargs='+', help='file, directory, or - for stdin to stdout')
    parser.add_argument('-D', '--diff', action='store_true', help='show unified diffs')
    parser.add_argument('-W', '--overwrite', action='store_true', help='update changed files in place')
    parser.add_argument('--dry-run', action='store_true', help='with -W, report paths without writing')
    parser.add_argument('-j', '--workers', type=_workers, default=0, help='process count, 0 for serial or - for CPUs')
    parser.add_argument('-x', '--exclude-file', action='append', type=re.compile, default=[], help='match path regex')
    parser.add_argument('-X', '--exclude-src', action='append', type=re.compile, default=[], help='search source regex')
    args = parser.parse_args()

    if '-' in args.src:
        if args.src != ['-']:
            parser.error('stdin must be the only input')
        source = tks.Source.from_bytes(sys.stdin.buffer.read())
        sys.stdout.buffer.write(source.rewrite_bytes(DocstringFixer(source).edits()))
        return

    _Runner(
        print_diff=args.diff,
        overwrite=args.overwrite,
        dry_run=args.dry_run,
        num_workers=args.workers,
        exclude_file_pats=args.exclude_file,
        exclude_src_pats=args.exclude_src,
    ).run(args.src)


if __name__ == '__main__':
    _main()
