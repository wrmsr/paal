"""
Test-suite switches (repo root, outside the published package - nothing here affects the JIT itself).

The pyqbe and pyasm suites are large, slow, and rarely affected by work on paal proper. Skip them with:

    pytest paal --skip-backends                  # both
    pytest paal --skip-pyqbe / --skip-pyasm      # one

or the environment equivalents, for wrappers that can't pass flags: PAAL_TEST_SKIP_BACKENDS=1, PAAL_TEST_SKIP_PYQBE=1,
PAAL_TEST_SKIP_PYASM=1. Add `-n auto` (pytest-xdist) to run in parallel.
"""
import os
import pathlib

import pytest


_ROOT = pathlib.Path(__file__).parent

_SUITES = {
    'pyqbe': _ROOT / 'paal' / 'pyqbe',
    'pyasm': _ROOT / 'paal' / 'pyasm',
}


def _env(name: str) -> bool:
    return os.environ.get(name, '').strip().lower() not in ('', '0', 'false', 'no')


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup('paal')
    group.addoption('--skip-backends', action='store_true', help='skip the pyqbe and pyasm test suites')
    group.addoption('--skip-pyqbe', action='store_true', help='skip the pyqbe test suite')
    group.addoption('--skip-pyasm', action='store_true', help='skip the pyasm test suite')


def _skipped(config: pytest.Config) -> list[pathlib.Path]:
    both = config.getoption('--skip-backends') or _env('PAAL_TEST_SKIP_BACKENDS')
    return [
        path
        for name, path in _SUITES.items()
        if both or config.getoption(f'--skip-{name}') or _env(f'PAAL_TEST_SKIP_{name.upper()}')
    ]


def pytest_ignore_collect(collection_path: pathlib.Path, config: pytest.Config) -> bool | None:
    for root in _skipped(config):
        if collection_path == root or root in collection_path.parents:
            return True
    return None
