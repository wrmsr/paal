"""
Per-target tests: qbe's emitted assembly must be byte-identical to the golden assembly (the reference qbe's,
golden.py) for every corpus file and every supported target. Cross targets (arm64, rv64) additionally compile and run
under qemu when a cross toolchain is installed, mirroring qbe's tools/test.sh (and skipping gracefully when it is not,
like its exit 77).
"""
import io
import os.path
import subprocess

import pytest

from ...asm.arches import Arch
from ...utils import dataclasses as dc
from ..analysis.cfg import iter_blks
from ..driver import Driver
from ..emit.asm import AsmOut
from ..main import _targets
from . import golden
from . import harness


def _run_ours(ssa_file: str, target: str) -> subprocess.CompletedProcess:
    return golden.run_asm(ssa_file, target)


@pytest.mark.parametrize('target', harness.ALL_TARGETS)
def test_asm_matches_golden(any_ssa_file, target):
    with open(any_ssa_file) as f:
        text = f.read()
    if harness.target_skipped(text, target):
        pytest.skip(f'skip-marked for {target}')

    ours = _run_ours(any_ssa_file, target)
    assert ours.returncode == 0, ours.stderr
    assert ours.stdout == golden.read_asm(any_ssa_file, target)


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


@pytest.mark.parametrize('target', _targets(), ids=lambda t: t.name)
def test_emission_preserves_branch_edges(target):
    # The false edge is the fallthrough. Swapping the edges on the block
    # itself would reverse the branch if the same function were emitted again.
    il = """export function l $count(l %n) {
@start
    jmp @loop
@loop
    %v =l phi @start %n, @loop %dec
    %dec =l sub %v, 1
    %more =w csgtl %dec, 0
    jnz %more, @loop, @done
@done
    ret %dec
}
"""

    def checked_emit(fn, t_, strings, emit_state, out, options, stackmap_sink):
        branches = [(b, b.s1, b.s2, b.jmp.arg) for b in iter_blks(fn) if b.s2 is not None]
        assert any(b.link is s2 for b, _, s2, _ in branches)
        target.emitfn(fn, t_, strings, emit_state, out, options, stackmap_sink)
        for b, s1, s2, arg in branches:
            assert b.s1 is s1 and b.s2 is s2 and b.jmp.arg == arg
        if target.asmemitfn:
            arch = Arch.ARM64 if target.name.startswith('arm64') else Arch.AMD64
            target.asmemitfn(fn, t_, strings, emit_state, AsmOut(arch), options, stackmap_sink, None)
            for b, s1, s2, arg in branches:
                assert b.s1 is s1 and b.s2 is s2 and b.jmp.arg == arg

    Driver(dc.replace_(target, emitfn=checked_emit), io.StringIO()).parse(io.StringIO(il), '-')
