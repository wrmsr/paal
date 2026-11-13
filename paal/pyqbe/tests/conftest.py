import glob
import os.path
import sys


CASES_DIR = os.path.join(os.path.dirname(__file__), 'cases')
JITCASES_DIR = os.path.join(os.path.dirname(__file__), 'jitcases')


def all_ssa_files(underscore: bool = False) -> list[str]:
    # The corpus (cases/README.md): qbe's test/*.ssa and pyqbe's own cases. Like qbe's tools/test.sh the execution
    # tests leave out the `_`-prefixed dev/debug inputs; they are valid IL, and everything else runs them too.
    return sorted(
        f
        for f in glob.glob(os.path.join(CASES_DIR, '*.ssa'))
        if underscore or not os.path.basename(f).startswith('_')
    )


def pytest_configure(config):
    # several qbe passes recurse over the cfg/dom tree
    sys.setrecursionlimit(100000)


def pytest_generate_tests(metafunc):
    if 'ssa_file' in metafunc.fixturenames:
        files = all_ssa_files()
        metafunc.parametrize('ssa_file', files, ids=[os.path.basename(f) for f in files])
    if 'any_ssa_file' in metafunc.fixturenames:
        files = all_ssa_files(underscore=True)
        metafunc.parametrize('any_ssa_file', files, ids=[os.path.basename(f) for f in files])
    if 'jit_case' in metafunc.fixturenames:
        # (the largest first: under xdist the run is as long as the longest test, so it should start at once)
        files = sorted(glob.glob(os.path.join(JITCASES_DIR, '*.ssa.xz')), key=lambda f: -os.path.getsize(f))
        metafunc.parametrize('jit_case', files, ids=[os.path.basename(f).removesuffix('.ssa.xz') for f in files])
