"""Execution and validation engine for `x.ctests` (in-process `CompilerDriver` or host `cc`)."""
import concurrent.futures as cf
import os
import pathlib
import re
import stat
import subprocess
import tempfile
import time
import traceback
import typing as ta

from paal.targets import parse_cpu_caps
from paal.tools.c.configs import CompileConfig
from paal.tools.c.configs import LinkConfig
from paal.tools.c.configs import OptimizeConfig
from paal.tools.c.configs import PlatformBundle
from paal.tools.c.configs import load_platform_bundle
from paal.tools.c.configs import save_platform_bundle
from paal.tools.c.driver import CompilerDriver
from paal.tools.c.driver import SourceInput
from paal.tools.c.preprocess.native import NativePreprocessor
from paal.tools.c.probe import HostToolchainProber
from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.tools.c.vfs import VirtualFs
from paal.utils import check
from paal.utils import dataclasses as dc

from .types import Case
from .types import CaseKind
from .types import CaseOutcome
from .types import CaseResult
from .types import RunConfig
from .types import SkipCategory
from .types import SuiteSummary


##


_PP_TOKEN_RE = re.compile(r"[\w']+|[^\w\s]")


def normalize_pp_tokens(text: str) -> str:
    body = '\n'.join(
        line
        for line in text.splitlines()
        if not line.lstrip().startswith('#')
    )
    return ' '.join(_PP_TOKEN_RE.findall(body))


def _run_host_cmd(
        args: ta.Sequence[str],
        cwd: pathlib.Path,
        timeout_s: float,
) -> subprocess.CompletedProcess[bytes]:
    proc = subprocess.run(
        args,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout_s,
        check=False,
    )
    if proc.returncode != 0:
        stderr = proc.stderr.decode(errors='replace').strip()
        raise RuntimeError(f'host command exited with {proc.returncode}: {args[0]}\n{stderr}')
    return proc


def resolve_bundle(
        cfg: RunConfig,
        work_dir: pathlib.Path,
) -> tuple[PlatformBundle | None, pathlib.Path | None, TargetSpec]:
    if cfg.cc_only:
        return None, None, host_target()

    if cfg.bundle_path is not None:
        resolved = cfg.bundle_path.resolve(strict=True)
        bundle = load_platform_bundle(str(resolved))
        return bundle, resolved, bundle.target

    target = host_target()
    prober = HostToolchainProber(cc=cfg.cc, target=target)
    bundle = prober.probe()
    bundle_file = work_dir / 'host_bundle.json'
    save_platform_bundle(bundle, str(bundle_file))
    return bundle, bundle_file, bundle.target


class CaseExecutor:
    """Executes and validates individual test cases using Paal in-process or host `cc`."""

    def __init__(
            self,
            cfg: RunConfig,
            bundle: PlatformBundle | None,
    ) -> None:
        self._cfg = cfg
        self._bundle = bundle
        self._driver: CompilerDriver | None = None
        self._pp: NativePreprocessor | None = None
        self._vfs: VirtualFs | None = None
        self._base_compile_cfg: CompileConfig | None = None
        self._base_link_cfg: LinkConfig | None = None

        if bundle is not None:
            self._driver = CompilerDriver()
            self._pp = NativePreprocessor()
            self._vfs = bundle.build_vfs()
            cpu_caps = (
                parse_cpu_caps(bundle.target.arch.value, cfg.cpu_caps)
                if cfg.cpu_caps
                else 0
            )
            self._base_compile_cfg = CompileConfig(
                target=bundle.target,
                preprocess=bundle.preprocess,
                optimize=OptimizeConfig(
                    level=cfg.opt_level,
                    vectorize=cfg.vectorize,
                    vectorize_fast_math=cfg.vectorize_fast_math,
                ),
                target_cpu_caps=cpu_caps,
            )
            self._base_link_cfg = bundle.effective_link

    def _compile_config_for(self, case: Case) -> CompileConfig:
        base = check.not_none(self._base_compile_cfg)
        if not case.include_dirs:
            return base

        pp = dc.replace(
            base.preprocess,
            include_dirs=(*(str(d) for d in case.include_dirs), *base.preprocess.include_dirs),
        )
        return dc.replace(base, preprocess=pp)

    def _link_config_for(self, case: Case) -> LinkConfig:
        base = check.not_none(self._base_link_cfg)
        if not case.link_math or 'm' in base.libraries:
            return base

        return dc.replace(base, libraries=(*base.libraries, 'm'))

    def _run_preprocess_case(
            self,
            case: Case,
            work_dir: pathlib.Path,
    ) -> None:
        if self._cfg.cc_only:
            cmd = [
                self._cfg.cc,
                '-E',
                '-P',
                '-std=c11',
                *(arg for inc in case.include_dirs for arg in ('-I', str(inc))),
                str(case.source),
            ]
            proc = subprocess.run(
                cmd,
                cwd=work_dir,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=self._cfg.compile_timeout_s,
                check=False,
            )
            if case.expect_error:
                if proc.returncode == 0:
                    raise AssertionError('expected preprocessing failure, but host cc succeeded')
                return

            if proc.returncode != 0:
                stderr = proc.stderr.decode(errors='replace').strip()
                raise RuntimeError(f'host preprocessor exited with {proc.returncode}\n{stderr}')

            actual_text = proc.stdout.decode(errors='replace')
        else:
            pp = check.not_none(self._pp)
            vfs = check.not_none(self._vfs)
            bundle = check.not_none(self._bundle)
            compile_cfg = self._compile_config_for(case)
            src_text = case.source.read_text(encoding='utf-8')
            try:
                pp_res = pp.preprocess(
                    src_text,
                    filename=str(case.source),
                    config=compile_cfg.preprocess,
                    vfs=vfs,
                    target=bundle.target,
                )
            except Exception:
                if case.expect_error:
                    return
                raise

            if case.expect_error:
                raise AssertionError('expected preprocessing failure, but paal succeeded')

            actual_text = pp_res.source

        if case.expected_pp_path is not None:
            expected_norm = normalize_pp_tokens(case.expected_pp_path.read_text(encoding='utf-8'))
            actual_norm = normalize_pp_tokens(actual_text)
            if actual_norm != expected_norm:
                raise AssertionError(
                    f'preprocessed output mismatch:\n  expected: {expected_norm!r}\n  actual:   {actual_norm!r}',
                )

    def _build_executable(
            self,
            case: Case,
            work_dir: pathlib.Path,
    ) -> pathlib.Path:
        exe = work_dir / 'test_bin'
        obj = work_dir / 'test_obj.o'
        libs = ['-lm'] if case.link_math else []
        inc_flags = [arg for inc in case.include_dirs for arg in ('-I', str(inc))]

        if self._cfg.cc_only:
            base_cmd = [self._cfg.cc, '-std=c11', f'-O{self._cfg.opt_level}', *inc_flags]
            if case.helpers:
                _run_host_cmd(
                    [*base_cmd, '-c', str(case.source), '-o', str(obj)],
                    work_dir,
                    self._cfg.compile_timeout_s,
                )
            else:
                _run_host_cmd(
                    [*base_cmd, str(case.source), '-o', str(exe), *libs],
                    work_dir,
                    self._cfg.compile_timeout_s,
                )
        else:
            driver = check.not_none(self._driver)
            vfs = check.not_none(self._vfs)
            compile_cfg = self._compile_config_for(case)
            if case.helpers:
                unit_res = driver.compile_unit(
                    SourceInput(str(case.source)),
                    config=compile_cfg,
                    vfs=vfs,
                )
                obj.write_bytes(unit_res.object_bytes)
            else:
                link_cfg = self._link_config_for(case)
                _, linked = driver.build_executable(
                    [SourceInput(str(case.source))],
                    compile_config=compile_cfg,
                    link_config=link_cfg,
                    vfs=vfs,
                )
                exe.write_bytes(linked.data)
                exe.chmod(exe.stat().st_mode | stat.S_IXUSR)

        if case.helpers:
            _run_host_cmd(
                [self._cfg.cc, '-DSUPPRESS_WARNINGS', str(obj), *(str(h) for h in case.helpers), '-o', str(exe), *libs],
                work_dir,
                self._cfg.compile_timeout_s,
            )

        if not exe.is_file():
            raise RuntimeError('build produced no executable')

        return exe

    def _run_binary_case(
            self,
            case: Case,
            work_dir: pathlib.Path,
    ) -> None:
        exe = self._build_executable(case, work_dir)
        if case.kind is CaseKind.COMPILE:
            return

        with (
            (work_dir / 'stdout.bin').open('w+b') as out_f,
            (work_dir / 'stderr.bin').open('w+b') as err_f,
        ):
            proc = subprocess.run(
                [str(exe)],
                cwd=work_dir,
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
                timeout=self._cfg.run_timeout_s,
                check=False,
            )

            if proc.returncode != case.expected_status:
                err_f.seek(0)
                stderr_snippet = err_f.read(256)
                detail = f'expected exit {case.expected_status}, got {proc.returncode}'
                if stderr_snippet:
                    detail += f' (stderr={stderr_snippet!r})'
                raise AssertionError(detail)

            if case.expected_stdout is not None:
                out_f.seek(0)
                actual_out = out_f.read(len(case.expected_stdout) + 256)
                if actual_out != case.expected_stdout:
                    raise AssertionError(f'expected stdout {case.expected_stdout!r}, got {actual_out!r}')

            if case.require_empty_stderr:
                err_f.seek(0)
                actual_err = err_f.read(256)
                if actual_err:
                    raise AssertionError(f'expected empty stderr, got {actual_err!r}')

    def execute_case(
            self,
            case: Case,
            scratch_parent: pathlib.Path,
    ) -> CaseResult:
        if case.skip is not None:
            return CaseResult(case=case, outcome=CaseOutcome.SKIP)

        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory(dir=scratch_parent) as case_dir:
                work_dir = pathlib.Path(case_dir)
                if case.kind is CaseKind.PREPROCESS:
                    self._run_preprocess_case(case, work_dir)
                else:
                    self._run_binary_case(case, work_dir)
        except Exception as exc:  # noqa: BLE001
            return CaseResult(
                case=case,
                outcome=CaseOutcome.FAIL,
                elapsed_s=time.monotonic() - t0,
                error_type=type(exc).__name__,
                message=str(exc),
                traceback_text=traceback.format_exc(),
            )

        return CaseResult(
            case=case,
            outcome=CaseOutcome.PASS,
            elapsed_s=time.monotonic() - t0,
        )

    def verify_sanity(self, scratch_parent: pathlib.Path) -> None:
        """Verify compiler produces real exit codes and stdout before running full suites."""

        with tempfile.TemporaryDirectory(dir=scratch_parent, prefix='sanity-') as tmp:
            td = pathlib.Path(tmp)

            rc_src = td / 'sanity_rc.c'
            rc_src.write_text('int main(void) { return 42; }\n', encoding='utf-8')
            rc_case = Case(suite='_sanity', name='return_code', source=rc_src, expected_status=42)
            rc_res = self.execute_case(rc_case, td)
            if rc_res.outcome is not CaseOutcome.PASS:
                raise RuntimeError(f'Compiler sanity check (return code) failed: {rc_res.error_type}: {rc_res.message}')

            out_src = td / 'sanity_out.c'
            out_src.write_text(
                'int puts(const char *s);\nint main(void) { puts("paal-ctests-ok"); return 0; }\n',
                encoding='utf-8',
            )
            out_case = Case(
                suite='_sanity',
                name='stdout',
                source=out_src,
                expected_status=0,
                expected_stdout=b'paal-ctests-ok\n',
                require_empty_stderr=True,
            )
            out_res = self.execute_case(out_case, td)
            if out_res.outcome is not CaseOutcome.PASS:
                raise RuntimeError(f'Compiler sanity check (stdout) failed: {out_res.error_type}: {out_res.message}')


##
# Per-worker subprocess state for `ProcessPoolExecutor` (one instance per child process).

_WORKER_EXECUTOR: CaseExecutor | None = None
_WORKER_SCRATCH: pathlib.Path | None = None


def _init_worker(
        cfg: RunConfig,
        bundle_path: pathlib.Path | None,
        scratch_parent: pathlib.Path,
) -> None:
    global _WORKER_EXECUTOR
    global _WORKER_SCRATCH

    bundle = load_platform_bundle(str(bundle_path)) if bundle_path is not None else None
    _WORKER_EXECUTOR = CaseExecutor(cfg, bundle)
    _WORKER_SCRATCH = scratch_parent


def _run_case_in_worker(case: Case) -> CaseResult:
    executor = check.not_none(_WORKER_EXECUTOR)
    scratch = check.not_none(_WORKER_SCRATCH)
    return executor.execute_case(case, scratch)


def execute_cases(
        cases: ta.Sequence[Case],
        cfg: RunConfig,
        *,
        bundle: PlatformBundle | None,
        bundle_path: pathlib.Path | None,
        scratch_parent: pathlib.Path,
        on_result: ta.Callable[[CaseResult], None] | None = None,
) -> list[CaseResult]:
    active = [c for c in cases if c.skip is None]
    results: list[CaseResult] = []

    if cfg.jobs <= 1 or len(active) <= 1:
        executor = CaseExecutor(cfg, bundle)
        for case in cases:
            res = executor.execute_case(case, scratch_parent)
            results.append(res)
            if on_result is not None:
                on_result(res)
        return results

    max_workers = min(cfg.jobs, len(active))
    with cf.ProcessPoolExecutor(
        max_workers=max_workers,
        initializer=_init_worker,
        initargs=(cfg, bundle_path, scratch_parent),
    ) as pool:
        future_map: dict[int, cf.Future[CaseResult]] = {}
        ordered: list[CaseResult | None] = [None] * len(cases)

        for idx, case in enumerate(cases):
            if case.skip is not None:
                res = CaseResult(case=case, outcome=CaseOutcome.SKIP)
                ordered[idx] = res
                if on_result is not None:
                    on_result(res)
            else:
                future_map[idx] = pool.submit(_run_case_in_worker, case)

        for idx, fut in future_map.items():
            res = fut.result()
            ordered[idx] = res
            if on_result is not None:
                on_result(res)

    return [check.not_none(r) for r in ordered]


def summarize_results(
        suite_name: str,
        results: ta.Sequence[CaseResult],
        elapsed_s: float,
) -> SuiteSummary:
    passed = 0
    failed = 0
    skipped = 0
    skipped_by_cat: dict[SkipCategory, int] = {}
    failures: list[CaseResult] = []

    for res in results:
        if res.outcome is CaseOutcome.PASS:
            passed += 1
        elif res.outcome is CaseOutcome.FAIL:
            failed += 1
            failures.append(res)
        else:
            skipped += 1
            if res.case.skip is not None:
                cat = res.case.skip.category
                skipped_by_cat[cat] = skipped_by_cat.get(cat, 0) + 1

    return SuiteSummary(
        suite=suite_name,
        passed=passed,
        failed=failed,
        skipped=skipped,
        skipped_by_category=frozendict(skipped_by_cat),
        elapsed_s=elapsed_s,
        failures=tuple(failures),
    )


def default_jobs() -> int:
    return min(os.cpu_count() or 1, 16)
