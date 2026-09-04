import glob
import os.path
import shutil
import subprocess
import sys

import pytest


QBE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'ref', 'qbe'))


def all_ssa_files(underscore: bool = False) -> list[str]:
    # mirror tools/test.sh: test/[!_]*.ssa; the `_`-prefixed dev/debug inputs are excluded from execution there,
    # but they are valid IL and we run them through the differential tests
    return sorted(
        f
        for f in glob.glob(os.path.join(QBE_DIR, 'test', '*.ssa'))
        if underscore or not os.path.basename(f).startswith('_')
    )


def pytest_configure(config):
    # several qbe passes recurse over the cfg/dom tree
    sys.setrecursionlimit(100000)


@pytest.fixture(scope='session')
def qbe_ref(tmp_path_factory) -> str:
    """Build the reference qbe binary from the submodule sources (per test session, out of tree)."""

    bdir = tmp_path_factory.mktemp('qbe-ref')
    for pat in ('*.c', '*.h', 'Makefile'):
        for f in glob.glob(os.path.join(QBE_DIR, pat)):
            shutil.copy(f, bdir)
    for sub in ('amd64', 'arm64', 'rv64'):
        shutil.copytree(os.path.join(QBE_DIR, sub), os.path.join(bdir, sub))
    subprocess.run(
        ['make', '-j', str(os.cpu_count() or 4), 'qbe'],
        cwd=bdir,
        check=True,
        capture_output=True,
    )
    return os.path.join(bdir, 'qbe')


def pytest_generate_tests(metafunc):
    if 'ssa_file' in metafunc.fixturenames:
        files = all_ssa_files()
        metafunc.parametrize('ssa_file', files, ids=[os.path.basename(f) for f in files])
    if 'any_ssa_file' in metafunc.fixturenames:
        files = all_ssa_files(underscore=True)
        metafunc.parametrize('any_ssa_file', files, ids=[os.path.basename(f) for f in files])
