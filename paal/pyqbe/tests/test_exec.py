"""
The tools/test.sh equivalent: compile each corpus .ssa with pyqbe, link the emitted assembly with the test's
embedded C driver, run the executable (argv `a b c`), and compare stdout with the embedded expected output (or
check for exit status 0). Native host target here (`pyqbe`'s default target); cross targets run under qemu in
test_targets when toolchains exist.
"""
import os.path
import subprocess
import sys

import pytest

from . import harness


def test_exec_native(ssa_file, tmp_path):
    target = harness.native_target()
    with open(ssa_file) as f:
        text = f.read()
    if harness.target_skipped(text, target):
        pytest.skip(f'skip-marked for {target}')

    asm = os.path.join(tmp_path, 'out.s')
    p = subprocess.run(
        [sys.executable, '-m', __package__.rpartition('.')[0], '-t', target, '-o', asm, ssa_file],
        check=False,
        capture_output=True,
        text=True,
        cwd=harness.ROOT_DIR,
    )
    assert p.returncode == 0, p.stderr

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
        ['cc', '-g', '-o', exe, *srcs, '-lpthread'],
        check=False,
        capture_output=True,
        text=True,
    )
    assert cc.returncode == 0, cc.stderr

    run = subprocess.run(
        [exe, 'a', 'b', 'c'],
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if output.strip():
        assert run.stdout.replace('\r', '') == output
    else:
        assert run.returncode == 0
