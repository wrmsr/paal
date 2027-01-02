"""External C compiler conformance test suite runners for `paal.tools.c`."""
from .cli import (
    build_arg_parser,
    run_cli,
)
from .registry import (
    SUITE_ORDER,
    default_suite_root,
    find_repo_root,
    get_suite,
    list_suite_names,
)
from .runner import (
    CaseExecutor,
    execute_cases,
    normalize_pp_tokens,
    resolve_bundle,
    summarize_results,
)
from .suites import (
    CTestSuite,
    SkipRule,
    resolve_skip,
)
from .types import (
    Case,
    CaseKind,
    CaseOutcome,
    CaseResult,
    DiscoverContext,
    RunConfig,
    SkipCategory,
    SkipReason,
    SuiteSummary,
)
