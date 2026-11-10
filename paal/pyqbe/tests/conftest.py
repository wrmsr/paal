import glob
import os.path
import shutil
import subprocess
import sys
import time

import pytest


QBE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'ref', 'qbe'))
PATCHES_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'patches'))
CASES_DIR = os.path.join(os.path.dirname(__file__), 'cases')


def all_ssa_files(underscore: bool = False) -> list[str]:
    # mirror tools/test.sh: test/[!_]*.ssa; the `_`-prefixed dev/debug inputs are excluded from execution there,
    # but they are valid IL and we run them through the differential tests. Plus pyqbe's own cases (tests/cases):
    # the inputs behind the patches the reference is built with, in the corpus format.
    return sorted(
        f
        for f in glob.glob(os.path.join(QBE_DIR, 'test', '*.ssa')) + glob.glob(os.path.join(CASES_DIR, '*.ssa'))
        if underscore or not os.path.basename(f).startswith('_')
    )


def pytest_configure(config):
    # several qbe passes recurse over the cfg/dom tree
    sys.setrecursionlimit(100000)


def _build_qbe(bdir: str) -> str:
    for pat in ('*.c', '*.h', 'Makefile'):
        for f in glob.glob(os.path.join(QBE_DIR, pat)):
            shutil.copy(f, bdir)
    for sub in ('amd64', 'arm64', 'rv64'):
        shutil.copytree(os.path.join(QBE_DIR, sub), os.path.join(bdir, sub))
    for patch in sorted(glob.glob(os.path.join(PATCHES_DIR, '*.patch'))):
        # a fix pyqbe carries that the reference does not have yet (each patch's header says which): applied to the
        # reference's sources, so the differential suite compares against a reference that computes the same thing
        with open(patch) as fh:
            subprocess.run(['patch', '-p1', '-d', bdir], stdin=fh, check=True, capture_output=True)
    subprocess.run(
        ['make', '-j', str(os.cpu_count() or 4), 'qbe'],
        cwd=bdir,
        check=True,
        capture_output=True,
    )
    return os.path.join(bdir, 'qbe')


@pytest.fixture(scope='session')
def qbe_ref(tmp_path_factory, request) -> str:
    """
    Build the reference qbe binary from the submodule sources (per test session, out of tree). Under pytest-xdist the
    workers share one build - in the session temp dir all workers have in common, the first to take the lock builds it.
    """

    if getattr(request.config, 'workerinput', None) is None:  # not an xdist worker
        return _build_qbe(str(tmp_path_factory.mktemp('qbe-ref')))

    shared = tmp_path_factory.getbasetemp().parent
    bdir = shared / 'qbe-ref'
    done = shared / 'qbe-ref.done'
    try:
        fd = os.open(shared / 'qbe-ref.lock', os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        deadline = time.monotonic() + 600
        while not done.exists():
            if time.monotonic() > deadline:
                raise TimeoutError('waited 10 min for another worker to build the reference qbe') from None
            time.sleep(0.1)
        return str(bdir / 'qbe')
    os.close(fd)
    bdir.mkdir()
    path = _build_qbe(str(bdir))
    done.touch()
    return path


def pytest_generate_tests(metafunc):
    if 'ssa_file' in metafunc.fixturenames:
        files = all_ssa_files()
        metafunc.parametrize('ssa_file', files, ids=[os.path.basename(f) for f in files])
    if 'any_ssa_file' in metafunc.fixturenames:
        files = all_ssa_files(underscore=True)
        metafunc.parametrize('any_ssa_file', files, ids=[os.path.basename(f) for f in files])
