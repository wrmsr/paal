"""
Parallel, realtime-streaming wrapper around `clang-tidy` with end-of-run summary statistics.

`clang-tidy` buffers diagnostics in memory across all input files until the entire invocation finishes. Running one
`clang-tidy` process per translation unit in parallel streams each file's diagnostics as soon as it finishes,
deduplicates shared header diagnostics across translation units, and prints per-check and per-file summary counts at
the end.
"""
import argparse
import collections
import concurrent.futures as cf
import dataclasses as dc
import os
import os.path
import platform
import re
import subprocess
import sys
import sysconfig
import time
import typing as ta


##


_ANSI_RE = re.compile(r'\x1b\[[0-9;]*m')

_DIAG_RE = re.compile(
    r'^(?P<path>.+?):(?P<line>\d+):(?P<col>\d+): '
    r'(?P<severity>warning|error|fatal error): '
    r'(?P<message>.+?)(?: \[(?P<check>[^\]]+)\])?$',
)

_STDERR_NOISE_RE = re.compile(
    r'^(?:\d+ warnings? generated\.|Suppressed \d+ warnings .*|Use -header-filter=.*)$',
)

_DEFAULT_COMPILER_ARGS: tuple[str, ...] = (
    '-std=c++20',
    '-Ipaal/_rt',
    '-Wall',
    '-Wextra',
    '-Wno-unused-parameter',
)


@dc.dataclass(frozen=True)
class Diagnostic:
    path: str
    line: int
    col: int
    severity: str
    check: str
    raw_lines: tuple[str, ...]
    dedup_key: str


@dc.dataclass(frozen=True)
class FileResult:
    file: str
    elapsed_s: float
    returncode: int
    diagnostics: tuple[Diagnostic, ...]
    preamble: tuple[str, ...]
    stderr_lines: tuple[str, ...]


def strip_ansi(text: str) -> str:
    return _ANSI_RE.sub('', text)


def _trim_leading_reset(line: str) -> str:
    while line.startswith('\x1b[0m'):
        line = line[4:]
    return line


def _is_noise_line(line: str) -> bool:
    return _STDERR_NOISE_RE.match(strip_ansi(line).strip()) is not None


def parse_diagnostics(output: str) -> tuple[tuple[Diagnostic, ...], tuple[str, ...]]:
    """Parse `clang-tidy` stdout into structured diagnostic blocks and any leading non-diagnostic lines."""

    diagnostics: list[Diagnostic] = []
    preamble: list[str] = []

    cur_match: re.Match[str] | None = None
    cur_raw: list[str] = []
    cur_plain: list[str] = []

    def flush() -> None:
        nonlocal cur_match
        if cur_match is None:
            return
        while cur_raw and _is_noise_line(cur_raw[-1]):
            cur_raw.pop()
            cur_plain.pop()
        severity = cur_match.group('severity')
        check = cur_match.group('check') or severity
        diagnostics.append(Diagnostic(
            path=cur_match.group('path'),
            line=int(cur_match.group('line')),
            col=int(cur_match.group('col')),
            severity=severity,
            check=check,
            raw_lines=tuple(cur_raw),
            dedup_key='\n'.join(cur_plain),
        ))
        cur_match = None
        cur_raw.clear()
        cur_plain.clear()

    for raw_line in output.splitlines():
        plain_line = strip_ansi(raw_line)
        m = _DIAG_RE.match(plain_line)
        if m is not None:
            flush()
            cur_match = m
            cur_raw.append(_trim_leading_reset(raw_line))
            cur_plain.append(plain_line)
        elif cur_match is not None:
            cur_raw.append(raw_line)
            cur_plain.append(plain_line)
        elif raw_line.strip() and not _is_noise_line(raw_line):
            preamble.append(raw_line)

    flush()
    return tuple(diagnostics), tuple(preamble)


def filter_stderr(stderr: str) -> tuple[str, ...]:
    return tuple(
        line
        for line in stderr.splitlines()
        if line.strip() and not _is_noise_line(line)
    )


def _display_path(path: str, cwd: str) -> str:
    abs_path = os.path.abspath(path)
    try:
        rel = os.path.relpath(abs_path, cwd)
    except ValueError:
        return path
    if rel == '..' or rel.startswith('..' + os.sep):
        return path
    return rel


def _python_compiler_flags() -> list[str]:
    paths = sysconfig.get_paths()
    flags = [
        f'-I{paths["include"]}',
        f'-I{paths["platinclude"]}',
    ]
    if platform.system() == 'Darwin':
        sdk = subprocess.check_output(
            ['xcrun', '--show-sdk-path'],
            text=True,
            timeout=30,
        ).strip()
        if sdk:
            flags.extend(['-isysroot', sdk])
    return flags


def _run_one(
    file: str,
    *,
    clang_tidy: str,
    header_filter: str | None,
    use_color: bool,
    extra_tidy_args: ta.Sequence[str],
    compiler_args: ta.Sequence[str],
    timeout_s: float,
) -> FileResult:
    cmd = [clang_tidy, '--quiet']
    if header_filter:
        cmd.append(f'--header-filter={header_filter}')
    if use_color:
        cmd.append('--use-color')
    cmd.extend(extra_tidy_args)
    cmd.append(file)
    cmd.append('--')
    cmd.extend(compiler_args)

    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        return FileResult(
            file=file,
            elapsed_s=time.monotonic() - t0,
            returncode=124,
            diagnostics=(),
            preamble=(),
            stderr_lines=(f'{file}: clang-tidy timed out after {timeout_s:.0f}s',),
        )
    except OSError as exc:
        return FileResult(
            file=file,
            elapsed_s=time.monotonic() - t0,
            returncode=127,
            diagnostics=(),
            preamble=(),
            stderr_lines=(f'{file}: failed to execute {clang_tidy!r}: {exc}',),
        )

    diagnostics, preamble = parse_diagnostics(proc.stdout)
    stderr_lines = filter_stderr(proc.stderr)
    return FileResult(
        file=file,
        elapsed_s=time.monotonic() - t0,
        returncode=proc.returncode,
        diagnostics=diagnostics,
        preamble=preamble,
        stderr_lines=stderr_lines,
    )


def format_summary(
    *,
    by_check: collections.Counter[str],
    by_file: collections.Counter[str],
    n_warnings: int,
    n_errors: int,
    n_files: int,
    elapsed_s: float,
) -> str:
    lines = [
        f'Summary: {n_warnings} warnings, {n_errors} errors across {n_files} files ({elapsed_s:.1f}s)',
    ]
    if by_check:
        lines.append('')
        lines.append('By check:')
        for check, count in by_check.most_common():
            lines.append(f'  {count:4d}  {check}')
    if by_file:
        lines.append('')
        lines.append('By file:')
        for path, count in by_file.most_common():
            lines.append(f'  {count:4d}  {path}')
    return '\n'.join(lines) + '\n'


def _split_argv(argv: ta.Sequence[str]) -> tuple[list[str], list[str] | None]:
    if '--' not in argv:
        return list(argv), None
    idx = argv.index('--')
    return list(argv[:idx]), list(argv[idx + 1:])


def _parse_args(argv: ta.Sequence[str]) -> tuple[argparse.Namespace, list[str] | None]:
    own_argv, compiler_args = _split_argv(argv)
    parser = argparse.ArgumentParser(
        prog='python -m paal.tools.clangtidy',
        description='Run clang-tidy per file in parallel with realtime streaming and summary stats.',
    )
    parser.add_argument(
        '--clang-tidy',
        default='clang-tidy',
        help='clang-tidy executable path (default: clang-tidy)',
    )
    parser.add_argument(
        '--header-filter',
        default='paal/_rt/',
        help='regex passed to clang-tidy --header-filter (empty to omit)',
    )
    parser.add_argument(
        '-j',
        '--jobs',
        type=int,
        default=0,
        help='parallel worker count (default: min(files, cpu_count))',
    )
    parser.add_argument(
        '--timeout',
        type=float,
        default=300.0,
        help='per-file timeout in seconds (default: 300)',
    )
    parser.add_argument(
        '--summary-only',
        action='store_true',
        help='suppress individual diagnostics and print only progress and summary',
    )
    parser.add_argument(
        '--no-progress',
        action='store_true',
        help='suppress per-file progress lines on stderr',
    )
    parser.add_argument(
        '--no-python-flags',
        action='store_true',
        help='do not automatically append CPython include / Darwin sysroot compiler flags',
    )
    parser.add_argument(
        '--color',
        choices=('auto', 'always', 'never'),
        default='auto',
        help='colored diagnostics mode (default: auto)',
    )
    parser.add_argument(
        '--clang-tidy-arg',
        action='append',
        default=[],
        help='extra flag forwarded directly to clang-tidy (repeatable)',
    )
    parser.add_argument(
        'files',
        nargs='+',
        help='source files to analyze (pass compiler flags after --)',
    )
    return parser.parse_args(own_argv), compiler_args


def run(argv: ta.Sequence[str] | None = None) -> int:
    ns, raw_compiler_args = _parse_args(sys.argv[1:] if argv is None else argv)

    compiler_args = list(_DEFAULT_COMPILER_ARGS if raw_compiler_args is None else raw_compiler_args)
    if not ns.no_python_flags:
        compiler_args.extend(_python_compiler_flags())

    if ns.color == 'always':
        use_color = True
    elif ns.color == 'never':
        use_color = False
    else:
        use_color = sys.stdout.isatty()

    files: list[str] = list(ns.files)
    jobs = ns.jobs if ns.jobs > 0 else min(len(files), os.cpu_count() or 1)
    cwd = os.getcwd()
    width = len(str(len(files)))

    seen: set[str] = set()
    by_check: collections.Counter[str] = collections.Counter()
    by_file: collections.Counter[str] = collections.Counter()
    n_warnings = 0
    n_errors = 0
    exit_code = 0

    t_start = time.monotonic()

    with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
        futs = [
            pool.submit(
                _run_one,
                f,
                clang_tidy=ns.clang_tidy,
                header_filter=ns.header_filter or None,
                use_color=use_color,
                extra_tidy_args=ns.clang_tidy_arg,
                compiler_args=compiler_args,
                timeout_s=ns.timeout,
            )
            for f in files
        ]

        for done_idx, fut in enumerate(cf.as_completed(futs), start=1):
            res = fut.result()
            if res.returncode != 0 and exit_code == 0:
                exit_code = res.returncode

            fresh: list[Diagnostic] = []
            for d in res.diagnostics:
                if d.dedup_key in seen:
                    continue
                seen.add(d.dedup_key)
                fresh.append(d)
                by_check[d.check] += 1
                by_file[_display_path(d.path, cwd)] += 1
                if d.severity == 'warning':
                    n_warnings += 1
                else:
                    n_errors += 1

            if not ns.no_progress:
                disp = _display_path(res.file, cwd)
                status = f' rc={res.returncode}' if res.returncode != 0 else ''
                sys.stderr.write(
                    f'[{done_idx:>{width}}/{len(files)}] {disp} '
                    f'({len(fresh)} new, {res.elapsed_s:.1f}s{status})\n',
                )
                sys.stderr.flush()

            for line in res.stderr_lines:
                sys.stderr.write(line + '\n')
            if res.stderr_lines:
                sys.stderr.flush()

            if not ns.summary_only:
                for line in res.preamble:
                    sys.stdout.write(line + '\n')
                for d in fresh:
                    sys.stdout.write('\n'.join(d.raw_lines))
                    sys.stdout.write('\x1b[0m\n' if use_color else '\n')
                if res.preamble or fresh:
                    sys.stdout.flush()

    elapsed_s = time.monotonic() - t_start
    if (n_warnings or n_errors) and not ns.summary_only:
        sys.stdout.write('\n')
    sys.stdout.write(format_summary(
        by_check=by_check,
        by_file=by_file,
        n_warnings=n_warnings,
        n_errors=n_errors,
        n_files=len(files),
        elapsed_s=elapsed_s,
    ))
    sys.stdout.flush()
    return exit_code


def _main() -> None:
    raise SystemExit(run())


if __name__ == '__main__':
    _main()
