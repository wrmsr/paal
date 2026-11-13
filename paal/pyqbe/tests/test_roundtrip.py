"""
Parser/printer validation over the whole corpus: our print_fn dump must equal the golden `-d P` dump (the reference
qbe's, golden.py), byte for byte. (The dump itself is a debug format containing internal ops, so it is intentionally
not re-parseable - same as C qbe.)
"""
from . import golden
from . import harness


def test_parse_matches_golden(any_ssa_file):
    harness.setup_target()
    with open(any_ssa_file) as f:
        text = f.read()
    ours = harness.print_all_fns(text, any_ssa_file)
    assert ours == golden.parse_dump(golden.read_stages(any_ssa_file))
