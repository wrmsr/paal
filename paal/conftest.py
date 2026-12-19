"""
Test-suite switches (excluded from published packages via MANIFEST.in / pyproject.toml - nothing here affects the JIT
itself).

The qbe and asm suites are large, slow, and rarely affected by work on paal proper. Skip them with:

    pytest paal --skip-backends                  # both
    pytest paal --skip-qbe / --skip-asm      # one

or the environment equivalents, for wrappers that can't pass flags: PAAL_TEST_SKIP_BACKENDS=1, PAAL_TEST_SKIP_QBE=1,
PAAL_TEST_SKIP_ASM=1. Add `-n auto` (pytest-xdist) to run in parallel.

The JIT's own tests run under another engine (paal.engines) with:

    pytest paal/tests --engine rote

Every install() of the run that names no engine then installs that one, and a test that waits for the optimizing tier
waits for the engine's code instead. The tests that are about the built-in engine's internals - its tiers, its plans,
its metadata - say nothing of another engine: those listed in the engine's own skip file
(paal/<engine>/tests/builtin_suite_skips.txt, a test id or a file per line) are skipped.

With `--hookless` as well (an engine that can be: `--engine hir`), those installs are made with no eval-frame hook
(paal.hookless), and what the engine's hookless_suite_skips.txt lists is skipped too.
"""
import os
import pathlib

import pytest

from .tests.pytest import plugins as ptp


def pytest_addhooks(pluginmanager):
    ptp.add_hooks(pluginmanager)


_PAAL = pathlib.Path(__file__).resolve().parent

_SUITES = frozendict({
    'qbe': _PAAL / 'qbe',
    'asm': _PAAL / 'asm',
})


def _env(name: str) -> bool:
    return os.environ.get(name, '').strip().lower() not in ('', '0', 'false', 'no')


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup('paal')
    group.addoption(
        '--skip-backends',
        action='store_true',
        help='skip the qbe and asm test suites',
    )
    group.addoption(
        '--skip-qbe',
        action='store_true',
        help='skip the qbe test suite',
    )
    group.addoption(
        '--skip-asm',
        action='store_true',
        help='skip the asm test suite',
    )
    group.addoption(
        '--engine',
        default=None,
        help='run the JIT tests under this engine (paal.engines)',
    )
    group.addoption(
        '--hookless',
        action='store_true',
        help='... installed with no eval-frame hook (paal.hookless), where the engine can be: --engine hir',
    )
    parser.addoption(
        '--direct-entries',
        action='store_true',
        help='... with direct entries for compiled functions (docs/80), where the engine has them: --engine hir',
    )
    group.addoption(
        '--hir-refs',
        type=int,
        default=0,
        metavar='N',
        help="paal/hir/tests: hold every checked path's reference counts to the interpreter's over N calls",
    )


def pytest_configure(config: pytest.Config) -> None:
    engine = config.getoption('--engine')
    if engine is not None:
        from .api import set_default_engine  # noqa: PLC0415

        set_default_engine(engine)
    if config.getoption('--hookless'):
        from .api import set_default_hookless  # noqa: PLC0415

        set_default_hookless(True)
    if config.getoption('--direct-entries'):
        from .api import set_default_direct_entries  # noqa: PLC0415

        set_default_direct_entries(True)
    if config.getoption('--hir-refs'):
        from .hir import testing as hir_testing  # noqa: PLC0415

        hir_testing.REFS_CALLS = config.getoption('--hir-refs')


def _engine_skips(engine: str, *, hookless: bool = False) -> set[str]:
    # (--hookless: what the engine with no eval-frame hook does not do, besides - its own file)
    names = ['builtin_suite_skips.txt', *(['hookless_suite_skips.txt'] if hookless else [])]
    skips: set[str] = set()
    for name in names:
        path = _PAAL / engine / 'tests' / name
        if path.exists():
            skips |= {
                line.split('#', 1)[0].strip()
                for line in path.read_text().splitlines()
                if line.split('#', 1)[0].strip()
            }
    return skips


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    engine = config.getoption('--engine')
    hookless = bool(config.getoption('--hookless'))
    if engine is None and not hookless:
        return
    effective = engine or 'hir'
    skips = _engine_skips(effective, hookless=hookless)
    if not skips:
        return
    marker = pytest.mark.skip(reason=f'not applicable to {effective}' + (' --hookless' if hookless else ''))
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
    resolved = collection_path.resolve()
    for root in _skipped(config):
        if resolved == root or root in resolved.parents:
            return True
    return None
