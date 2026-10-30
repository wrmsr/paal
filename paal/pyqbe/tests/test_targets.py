"""
Per-target differential tests: pyqbe's emitted assembly must be byte-identical to the reference qbe's for every
corpus file and every supported target. Cross targets (arm64, rv64) additionally compile and run under qemu when a
cross toolchain is installed, mirroring tools/test.sh (and skipping gracefully when it is not, like its exit 77).
"""
import os.path
import subprocess
import sys

import pytest

from . import harness


def _run_ours(ssa_file: str, target: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, '-m', __package__.rpartition('.')[0], '-t', target, ssa_file],
        check=False,
        capture_output=True,
        text=True,
        cwd=harness.ROOT_DIR,
    )


@pytest.mark.parametrize('target', harness.ALL_TARGETS)
def test_asm_matches_reference(qbe_ref, any_ssa_file, target):
    with open(any_ssa_file) as f:
        text = f.read()
    if harness.target_skipped(text, target):
        pytest.skip(f'skip-marked for {target}')

    ours = _run_ours(any_ssa_file, target)
    assert ours.returncode == 0, ours.stderr

    ref = subprocess.run(
        [qbe_ref, '-t', target, any_ssa_file],
        check=True,
        capture_output=True,
        text=True,
    )
    assert ours.stdout == ref.stdout


@pytest.mark.parametrize('target', ['arm64', 'rv64'])
def test_exec_cross(ssa_file, target, tmp_path):
    cross = harness.find_cross(target)
    if cross is None:
        pytest.skip(f'no cross toolchain for {target}')
    cc_argv, qemu_argv = cross

    with open(ssa_file) as f:
        text = f.read()
    if harness.target_skipped(text, target):
        pytest.skip(f'skip-marked for {target}')

    ours = _run_ours(ssa_file, target)
    assert ours.returncode == 0, ours.stderr
    asm = os.path.join(tmp_path, 'out.s')
    with open(asm, 'w') as f:
        f.write(ours.stdout)

    driver = harness.extract_section('driver', text)
    output = harness.extract_section('output', text)

    srcs = [asm]
    if driver.strip():
        drv = os.path.join(tmp_path, 'drv.c')
        with open(drv, 'w') as f:
            f.write(driver)
        srcs = [drv, asm]

    exe = os.path.join(tmp_path, 't.exe')
    cc = subprocess.run(
        [*cc_argv, '-g', '-o', exe, *srcs, '-lpthread'],
        check=False,
        capture_output=True,
        text=True,
    )
    assert cc.returncode == 0, cc.stderr

    run = subprocess.run(
        [*qemu_argv, exe, 'a', 'b', 'c'],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if output.strip():
        assert run.stdout.replace('\r', '') == output
    else:
        assert run.returncode == 0
