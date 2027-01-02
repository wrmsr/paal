"""Unified CLI for running all or individual C compiler test suites in `x.ctests`."""
import argparse
import json
import pathlib
import platform
import sys
import tempfile
import time
import typing as ta

from .registry import default_suite_root
from .registry import find_repo_root
from .registry import get_suite
from .registry import list_suite_names
from .runner import CaseExecutor
from .runner import default_jobs
from .runner import execute_cases
from .runner import resolve_bundle
from .runner import summarize_results
from .types import Case
from .types import CaseOutcome
from .types import CaseResult
from .types import DiscoverContext
from .types import RunConfig
from .types import SkipCategory
from .types import SuiteSummary


##


def _parse_chapter_range(raw: str) -> tuple[int, int]:
    if '-' in raw:
        lo_s, hi_s = raw.split('-', 1)
        lo, hi = int(lo_s), int(hi_s)
    else:
        lo = hi = int(raw)

    if lo < 1 or hi > 20 or lo > hi:
        raise argparse.ArgumentTypeError(f'Invalid wacc chapter range {raw!r} (expected within 1-20)')
    return lo, hi


def _parse_root_overrides(
        raw_roots: ta.Sequence[str],
        selected_suites: ta.Sequence[str],
) -> dict[str, pathlib.Path]:
    overrides: dict[str, pathlib.Path] = {}
    for item in raw_roots:
        if '=' in item:
            suite_name, path_str = item.split('=', 1)
            overrides[suite_name] = pathlib.Path(path_str).resolve()
        elif len(selected_suites) == 1:
            overrides[selected_suites[0]] = pathlib.Path(item).resolve()
        else:
            raise ValueError(f'Ambiguous --root {item!r} with multiple suites; use SUITE=PATH')
    return overrides


def _format_skip_breakdown(skipped_by_cat: ta.Mapping[SkipCategory, int]) -> str:
    if not skipped_by_cat:
        return ''
    parts = [f'{cat.value}={count}' for cat, count in sorted(skipped_by_cat.items(), key=lambda kv: kv[0].value)]
    return ' (' + ', '.join(parts) + ')'


def _print_case_event(res: CaseResult, *, verbose: bool) -> None:
    if res.outcome is CaseOutcome.FAIL:
        print(f'FAIL {res.case.full_name}  {res.error_type}  {res.message}', flush=True)
        if verbose and res.traceback_text:
            print(res.traceback_text.rstrip(), flush=True)
    elif res.outcome is CaseOutcome.SKIP and verbose:
        reason = res.case.skip
        detail = f'[{reason.category.value}] {reason.detail}' if reason is not None else ''
        print(f'SKIP {res.case.full_name}  {detail}', flush=True)
    elif res.outcome is CaseOutcome.PASS and verbose:
        print(f'PASS {res.case.full_name}  ({res.elapsed_s * 1000:.1f} ms)', flush=True)


def _print_summary_table(summaries: ta.Sequence[SuiteSummary]) -> None:
    print()
    print(f'{"Suite":<12} {"Passed":>8} {"Failed":>8} {"Skipped":>8} {"Time":>8}  Skip breakdown')
    print('-' * 76)

    tot_p = tot_f = tot_s = 0
    tot_t = 0.0
    for s in summaries:
        tot_p += s.passed
        tot_f += s.failed
        tot_s += s.skipped
        tot_t += s.elapsed_s
        bk = _format_skip_breakdown(s.skipped_by_category).lstrip()
        print(f'{s.suite:<12} {s.passed:>8} {s.failed:>8} {s.skipped:>8} {s.elapsed_s:>7.2f}s  {bk}')

    if len(summaries) > 1:
        print('-' * 76)
        print(f'{"Total":<12} {tot_p:>8} {tot_f:>8} {tot_s:>8} {tot_t:>7.2f}s')


def _write_json_report(
        path: pathlib.Path,
        summaries: ta.Sequence[SuiteSummary],
        cfg: RunConfig,
) -> None:
    payload = {
        'mode': 'cc-only' if cfg.cc_only else 'paal',
        'opt_level': cfg.opt_level,
        'vectorize': cfg.vectorize,
        'cpu_caps': cfg.cpu_caps,
        'suites': [
            {
                'suite': s.suite,
                'passed': s.passed,
                'failed': s.failed,
                'skipped': s.skipped,
                'skipped_by_category': {cat.value: cnt for cat, cnt in s.skipped_by_category.items()},
                'elapsed_s': round(s.elapsed_s, 3),
                'failures': [
                    {
                        'name': f.case.full_name,
                        'error_type': f.error_type,
                        'message': f.message,
                    }
                    for f in s.failures
                ],
            }
            for s in summaries
        ],
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def build_arg_parser(default_suites: ta.Sequence[str] | None = None) -> argparse.ArgumentParser:
    known = list_suite_names()
    prog = (
        f'python -m x.ctests.suites.{default_suites[0]}'
        if default_suites and len(default_suites) == 1
        else 'python -m x.ctests'
    )
    ap = argparse.ArgumentParser(
        prog=prog,
        description='Run external C compiler conformance test suites against paal.tools.c or host cc.',
    )

    if default_suites is None:
        ap.add_argument(
            'suites',
            nargs='*',
            choices=[*known, 'all'],
            default=['all'],
            help=f'Suites to run ({", ".join(known)}, or all; default: all)',
        )

    ap.add_argument(
        '--root',
        action='append',
        default=[],
        help='Override checkout path (SUITE=PATH, or PATH when running one suite)',
    )
    ap.add_argument('--opt-level', type=int, choices=[0, 1], default=1, help='Optimization level (default: 1)')
    ap.add_argument('--vectorize', action='store_true', help='Enable QBE loop auto-vectorization')
    ap.add_argument(
        '--vectorize-fast-math',
        action='store_true',
        help='Allow reassociating FP reductions during auto-vectorization',
    )
    ap.add_argument('--cpu-caps', default=None, help='Target CPU capabilities spec (e.g. baseline, host, avx2)')
    ap.add_argument('--cc', default='cc', help='Host C compiler command or path (default: cc)')

    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--cc-only', action='store_true', help='Run baseline with host cc (-std=c11) instead of paal')
    mode.add_argument('--bundle', type=pathlib.Path, default=None, help='Reuse an existing PlatformBundle JSON/zip')

    ap.add_argument(
        '-j',
        '--jobs',
        type=int,
        default=default_jobs(),
        help=f'Worker process count (1 for in-process sequential; default: {default_jobs()})',
    )
    ap.add_argument('-k', dest='substr', default='', help='Only include cases whose full name contains this substring')
    ap.add_argument(
        '--include-known-gaps',
        action='store_true',
        help='Run cases normally skipped for documented paal.tools.c limitations',
    )
    ap.add_argument(
        '--include-invalid',
        action='store_true',
        help='Run upstream cases normally skipped as invalid ISO C11 or UB',
    )
    ap.add_argument(
        '--no-filter',
        action='store_true',
        help='Equivalent to --include-known-gaps --include-invalid',
    )
    ap.add_argument(
        '--wacc-chapters',
        type=_parse_chapter_range,
        default=(1, 20),
        help='Chapter range for wacc (e.g. 1-18 or 1-20; default: 1-20)',
    )
    ap.add_argument(
        '--no-cendol-pp',
        action='store_true',
        help='Exclude cendol pure preprocessor tests (tests/pp)',
    )
    ap.add_argument('--no-sanity-check', action='store_true', help='Skip initial return-code/stdout sanity check')
    ap.add_argument('--list', dest='list_only', action='store_true', help='List discovered cases and exit')
    ap.add_argument('--json', dest='json_out', type=pathlib.Path, default=None, help='Write JSON summary report')
    ap.add_argument('-v', '--verbose', action='store_true', help='Print per-case outcomes and failure tracebacks')
    return ap


def run_cli(
        argv: ta.Sequence[str] | None = None,
        *,
        default_suites: ta.Sequence[str] | None = None,
) -> int:
    ap = build_arg_parser(default_suites=default_suites)
    ns = ap.parse_args(argv)

    if default_suites is not None:
        selected = tuple(default_suites)
    else:
        raw_suites: list[str] = list(ns.suites)
        selected = list_suite_names() if 'all' in raw_suites else tuple(dict.fromkeys(raw_suites))

    repo_root = find_repo_root()
    root_overrides = _parse_root_overrides(ns.root, selected)

    run_cfg = RunConfig(
        opt_level=ns.opt_level,
        vectorize=bool(ns.vectorize),
        vectorize_fast_math=bool(ns.vectorize_fast_math),
        cpu_caps=ns.cpu_caps,
        cc=ns.cc,
        cc_only=bool(ns.cc_only),
        bundle_path=ns.bundle,
        jobs=max(1, ns.jobs),
        substr_filter=ns.substr,
        verbose=bool(ns.verbose),
        sanity_check=not bool(ns.no_sanity_check),
    )

    include_known_gaps = bool(ns.include_known_gaps or ns.no_filter)
    include_invalid = bool(ns.include_invalid or ns.no_filter)

    with tempfile.TemporaryDirectory(prefix='paal-ctests-') as tmp:
        work_root = pathlib.Path(tmp)
        bundle, bundle_path, target = resolve_bundle(run_cfg, work_root)

        ctx = DiscoverContext(
            target=target,
            host_arch=platform.machine(),
            host_os=sys.platform,
            cc_only=run_cfg.cc_only,
            include_known_gaps=include_known_gaps,
            include_invalid=include_invalid,
            wacc_chapters=ns.wacc_chapters,
            include_cendol_pp=not bool(ns.no_cendol_pp),
        )

        suite_cases: list[tuple[str, list[Case]]] = []
        for name in selected:
            suite = get_suite(name)
            root = root_overrides.get(name, default_suite_root(suite, repo_root))
            discovered = [
                case
                for case in suite.discover(root, ctx)
                if run_cfg.substr_filter in case.full_name
            ]
            suite_cases.append((name, discovered))

        if ns.list_only:
            total_run = total_skip = 0
            for _name, cases in suite_cases:
                for case in cases:
                    if case.skip is not None:
                        total_skip += 1
                        print(f'SKIP [{case.skip.category.value}] {case.full_name}  ({case.skip.detail})')
                    else:
                        total_run += 1
                        print(f'RUN  [{case.kind.value}] {case.full_name}')
            print(f'{total_run} runnable, {total_skip} skipped')
            return 0 if (total_run or total_skip) else 2

        if run_cfg.sanity_check:
            CaseExecutor(run_cfg, bundle).verify_sanity(work_root)

        summaries: list[SuiteSummary] = []
        for name, cases in suite_cases:
            t0 = time.monotonic()
            results = execute_cases(
                cases,
                run_cfg,
                bundle=bundle,
                bundle_path=bundle_path,
                scratch_parent=work_root,
                on_result=lambda res: _print_case_event(res, verbose=run_cfg.verbose),
            )
            summaries.append(summarize_results(name, results, time.monotonic() - t0))

    _print_summary_table(summaries)

    if ns.json_out is not None:
        _write_json_report(ns.json_out, summaries, run_cfg)

    total_passed = sum(s.passed for s in summaries)
    total_failed = sum(s.failed for s in summaries)
    if not (total_passed or total_failed):
        return 2
    return 1 if total_failed else 0


def _main() -> None:
    raise SystemExit(run_cli())


if __name__ == '__main__':
    _main()
