"""
Test-suite switches (repo root, outside the published package - nothing here affects the JIT itself).

The pyqbe and pyasm suites are large, slow, and rarely affected by work on paal proper. Skip them with:

    pytest paal --skip-backends                  # both
    pytest paal --skip-pyqbe / --skip-pyasm      # one

or the environment equivalents, for wrappers that can't pass flags: PAAL_TEST_SKIP_BACKENDS=1, PAAL_TEST_SKIP_PYQBE=1,
PAAL_TEST_SKIP_PYASM=1. Add `-n auto` (pytest-xdist) to run in parallel.

The JIT's own tests run under another engine (paal.engines) with:

    pytest paal/tests --engine rote

Every install() of the run that names no engine then installs that one, and a test that waits for the optimizing tier
waits for the engine's code instead. The tests that are about the built-in engine's internals - its tiers, its plans,
its metadata - say nothing of another engine: those listed in the engine's own skip file
(paal/<engine>/tests/builtin_suite_skips.txt, a test id or a file per line) are skipped.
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
    group.addoption('--engine', default=None, help='run the JIT tests under this engine (paal.engines)')


def pytest_configure(config: pytest.Config) -> None:
    engine = config.getoption('--engine')
    if engine is not None:
        from paal.api import set_default_engine  # noqa: PLC0415

        set_default_engine(engine)


def _engine_skips(engine: str) -> set[str]:
    path = _ROOT / 'paal' / engine / 'tests' / 'builtin_suite_skips.txt'
    if not path.exists():
        return set()
    return {
        line.split('#', 1)[0].strip()
        for line in path.read_text().splitlines()
        if line.split('#', 1)[0].strip()
    }


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    engine = config.getoption('--engine')
    if engine is None:
        return
    skips = _engine_skips(engine)
    marker = pytest.mark.skip(reason=f'about the built-in engine, not {engine}')
    for item in items:
        file = item.nodeid.split('::', 1)[0]
        if item.nodeid in skips or file in skips or item.nodeid.split('[', 1)[0] in skips:
            item.add_marker(marker)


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
