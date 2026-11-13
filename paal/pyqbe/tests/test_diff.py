"""
Stage dumps: pyqbe's `-d` dump of every stage (parsing through register allocation, amd64_sysv) against the golden
one, per corpus file - exact equality. The golden dumps were the reference qbe's (golden.py); a pass that computes
something else shows here first, with the function and the stage it shows in.
"""
from . import golden


def test_stage_dumps_match_golden(any_ssa_file):
    ours = golden.run_stages(any_ssa_file)
    assert ours.returncode == 0, ours.stderr[-4000:]
    want = golden.read_stages(any_ssa_file)
    if ours.stderr != want:
        raise AssertionError(f'{any_ssa_file}: the stage dumps differ at {golden.first_difference(ours.stderr, want)}')
