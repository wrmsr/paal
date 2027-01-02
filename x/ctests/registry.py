"""Suite registry and default `ref/ctests/` checkout resolution."""
import importlib
import pathlib
import typing as ta

from .suites.base import CTestSuite


##


SUITE_ORDER: tuple[str, ...] = (
    'wacc',
    'chambers',
    'lacc',
    'cendol',
)

_SUITE_CLASS_PATHS: ta.Mapping[str, tuple[str, str]] = frozendict({
    'wacc': ('wacc', 'WaccSuite'),
    'chambers': ('chambers', 'ChambersSuite'),
    'lacc': ('lacc', 'LaccSuite'),
    'cendol': ('cendol', 'CendolSuite'),
})


def find_repo_root(start: pathlib.Path | None = None) -> pathlib.Path:
    cur = (start or pathlib.Path(__file__)).resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / 'paal').is_dir() and (candidate / 'ref').is_dir():
            return candidate
    raise RuntimeError(f'Could not locate paal repository root from {cur}')


def list_suite_names() -> tuple[str, ...]:
    return SUITE_ORDER


def get_suite(name: str) -> CTestSuite:
    target = _SUITE_CLASS_PATHS.get(name)
    if target is None:
        known = ', '.join(SUITE_ORDER)
        raise KeyError(f'Unknown test suite {name!r} (expected one of: {known})')

    mod_name, cls_name = target
    mod = importlib.import_module(f'.suites.{mod_name}', package=__package__)
    cls: type[CTestSuite] = getattr(mod, cls_name)
    return cls()


def default_suite_root(
        suite: CTestSuite,
        repo_root: pathlib.Path | None = None,
) -> pathlib.Path:
    root = repo_root or find_repo_root()
    return root / suite.default_rel_root
