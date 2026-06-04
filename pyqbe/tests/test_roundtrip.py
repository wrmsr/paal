"""
Parser/printer validation over the whole qbe test corpus: our print_fn dump must equal the reference `qbe -d P`
dump, byte for byte. (The dump itself is a debug format containing internal ops, so it is intentionally not
re-parseable — same as C qbe.)
"""
import subprocess

from . import harness


def _ref_parse_dump(qbe_ref: str, ssa_file: str) -> str:
    p = subprocess.run(
        [qbe_ref, '-d', 'P', ssa_file],
        check=True,
        capture_output=True,
        text=True,
    )
    # stderr: per function: "**** Function f ****\n> After parsing:\n<printfn>\n"
    keep = []
    for line in p.stderr.splitlines(keepends=True):
        if line.startswith(('****', '> After parsing:')):
            continue
        if line == '\n':
            continue
        keep.append(line)
    return ''.join(keep)


def test_parse_matches_reference(qbe_ref, any_ssa_file):
    harness.setup_target()
    with open(any_ssa_file) as f:
        text = f.read()
    ours = harness.print_all_fns(text, any_ssa_file)
    ref = _ref_parse_dump(qbe_ref, any_ssa_file)
    assert ours == ref
