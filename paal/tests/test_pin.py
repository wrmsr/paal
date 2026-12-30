"""
The CPython pin, checked for consistency. paal targets exactly one CPython - the free-threaded build of one release -
named by PAAL_PY_VERSION in _rt/python.hh, which refuses to build against anything else (and _rt refuses to load into
anything else). Everything else that names the version must agree, so a bump that misses one fails here instead of
drifting quietly - doc 35 found the commit pyops records still naming 3.14.5 two bumps later. (The wheel Dockerfile's
base images and uv are pinned by digest, so only its PYTHON_VERSION is checkable here; its build asserts the rest.)

The source-tree checks skip outside a source checkout (an installed wheel carries the tests but not the tree).
"""
import os.path
import re
import sys
import sysconfig
import tomllib

import pytest

from .. import __about__
from .. import _rt
from .. import pyops


##


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
CPYTHON_DIR = os.path.join(REPO_ROOT, 'ref', 'cpython')


def _pin() -> tuple[str, int]:
    info = _rt.get_build_info()
    return info['pinned_python_version'], info['pinned_python_hexversion']


def _read(path: str) -> str:
    with open(path) as f:
        return f.read()


def _source_file(*parts: str) -> str:
    path = os.path.join(REPO_ROOT, *parts)
    if not os.path.isfile(path):
        pytest.skip(f'not a source checkout with {os.path.join(*parts)}')
    return path


def test_pin_is_the_running_interpreter() -> None:
    version, hexversion = _pin()
    major, minor, micro = map(int, version.split('.'))
    assert __about__.__python_version__ == (major, minor, micro)
    assert hexversion == (major << 24) | (minor << 16) | (micro << 8) | 0xF0  # python.hh's two macros agree (final)
    assert sys.hexversion == hexversion
    assert sysconfig.get_config_var('Py_GIL_DISABLED') == 1


def test_pyproject_requires_the_pin() -> None:
    with open(_source_file('pyproject.toml'), 'rb') as f:
        project = tomllib.load(f)['project']
    assert project['requires-python'] == f'=={_pin()[0]}'


def test_package_versions_agree() -> None:
    ver = __about__.__version__
    with open(_source_file('pyproject.toml'), 'rb') as f:
        project = tomllib.load(f)['project']
    assert project['version'] == ver
    assert project['optional-dependencies']['autoload'] == [f'paal-autoload=={ver}']

    with open(_source_file('paal_autoload', 'pyproject.toml'), 'rb') as f:
        auto_project = tomllib.load(f)['project']
    assert auto_project['version'] == ver
    assert auto_project['dependencies'] == [f'paal=={ver}']


def test_cpython_submodule_is_the_pin() -> None:
    patchlevel = _read(_source_file('ref', 'cpython', 'Include', 'patchlevel.h'))
    m = re.search(r'^#define PY_VERSION\s+"([^"]+)"', patchlevel, re.MULTILINE)
    assert m is not None
    assert m.group(1) == _pin()[0]


def test_pyops_dsl_is_the_submodule_copy() -> None:
    # pyops/csrc holds verbatim copies of the pinned CPython's DSL files, and pyops/__init__.py records its commit
    for name in ('bytecodes.c', 'optimizer_bytecodes.c'):
        upstream = _read(_source_file('ref', 'cpython', 'Python', name))
        assert _read(os.path.join(os.path.dirname(pyops.__file__), 'csrc', name)) == upstream, name

    # the submodule's checkout: ref/cpython/.git is a `gitdir:` pointer whose HEAD is the (detached) pinned commit
    gitdir = _read(_source_file('ref', 'cpython', '.git')).removeprefix('gitdir:').strip()
    head = _read(os.path.join(CPYTHON_DIR, gitdir, 'HEAD')).strip()
    if head.startswith('ref:'):
        pytest.skip('ref/cpython is on a branch, not the detached pinned commit')
    assert (pyops.__doc__ or '').strip() == head


def test_wheel_dockerfile_builds_the_pin() -> None:
    dockerfile = _read(_source_file('docker', 'wheel', 'Dockerfile'))
    m = re.search(r'^ARG PYTHON_VERSION=(\S+)$', dockerfile, re.MULTILINE)
    assert m is not None
    assert m.group(1) == _pin()[0]
    assert re.search(r'^ARG PY=cp315-cp315t$', dockerfile, re.MULTILINE)  # the free-threaded interpreter only
