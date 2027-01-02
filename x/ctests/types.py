"""Core data structures for `x.ctests` C compiler test suite runners."""
import dataclasses as dc
import pathlib
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.utils.enum import Enum


##


class CaseKind(Enum):
    RUN = 'run'
    COMPILE = 'compile'
    PREPROCESS = 'preprocess'


class SkipCategory(Enum):
    PLATFORM = 'platform'
    KNOWN_GAP = 'known_gap'
    INVALID_TEST = 'invalid_test'


class CaseOutcome(Enum):
    PASS = 'pass'  # noqa: S105
    FAIL = 'fail'
    SKIP = 'skip'


@dc.dataclass(frozen=True, slots=True)
class SkipReason:
    category: SkipCategory
    detail: str


@dc.dataclass(frozen=True, slots=True)
class Case:
    suite: str
    name: str
    source: pathlib.Path
    kind: CaseKind = CaseKind.RUN
    expected_status: int = 0
    expected_stdout: bytes | None = None
    require_empty_stderr: bool = False
    helpers: tuple[pathlib.Path, ...] = ()
    include_dirs: tuple[pathlib.Path, ...] = ()
    link_math: bool = False
    expect_error: bool = False
    expected_pp_path: pathlib.Path | None = None
    skip: SkipReason | None = None

    @property
    def full_name(self) -> str:
        return f'{self.suite}/{self.name}'


@dc.dataclass(frozen=True, slots=True)
class CaseResult:
    case: Case
    outcome: CaseOutcome
    elapsed_s: float = 0.0
    error_type: str = ''
    message: str = ''
    traceback_text: str = ''


@dc.dataclass(frozen=True, slots=True)
class DiscoverContext:
    target: TargetSpec
    host_arch: str
    host_os: str
    cc_only: bool = False
    include_known_gaps: bool = False
    include_invalid: bool = False
    wacc_chapters: tuple[int, int] = (1, 20)
    include_cendol_pp: bool = True


@dc.dataclass(frozen=True, slots=True)
class RunConfig:
    opt_level: int = 1
    vectorize: bool = False
    vectorize_fast_math: bool = False
    cpu_caps: str | None = None
    cc: str = 'cc'
    cc_only: bool = False
    bundle_path: pathlib.Path | None = None
    jobs: int = 1
    compile_timeout_s: float = 30.0
    run_timeout_s: float = 10.0
    substr_filter: str = ''
    verbose: bool = False
    sanity_check: bool = True


@dc.dataclass(frozen=True, slots=True)
class SuiteSummary:
    suite: str
    passed: int
    failed: int
    skipped: int
    skipped_by_category: ta.Mapping[SkipCategory, int]
    elapsed_s: float
    failures: tuple[CaseResult, ...] = ()

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.skipped
