"""
Base interface for `x.ctests` suites.

Individual suite modules (`wacc`, `chambers`, `lacc`, `cendol`) are intentionally not imported eagerly here so each
can be executed directly via `python -m x.ctests.suites.<name>` without triggering `runpy` pre-import warnings.
"""
from .base import (
    CTestSuite,
    SkipRule,
    resolve_skip,
)
