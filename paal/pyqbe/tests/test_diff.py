"""
Differential tests: pyqbe's `-d` stage dumps against the reference qbe's, per corpus file and pipeline stage —
exact equality now that the full back-end is translated for amd64.
"""
import subprocess
import sys

import pytest

from . import harness


_STAGES = 'MNCGKAILSR'


def _run_ref(qbe_ref: str, ssa_file: str, stage: str) -> str:
    p = subprocess.run(
        [qbe_ref, '-t', 'amd64_sysv', '-d', stage, ssa_file],
        check=True,
        capture_output=True,
        text=True,
    )
    return p.stderr


def _run_ours(ssa_file: str, stage: str) -> str:
    p = subprocess.run(
        [
            sys.executable,
            '-m',
            __package__.rpartition('.')[0],
            '-t',
            'amd64_sysv',
            '-d',
            stage,
            ssa_file,
        ],
        check=True,
        capture_output=True,
        text=True,
        cwd=harness.ROOT_DIR,
    )
    return p.stderr


@pytest.mark.parametrize('stage', list(_STAGES))
def test_stage_dump_matches_reference(qbe_ref, any_ssa_file, stage):
    ours = _run_ours(any_ssa_file, stage)
    ref = _run_ref(qbe_ref, any_ssa_file, stage)
    assert ours == ref
