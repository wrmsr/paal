"""
The JIT cases (jitcases/README.md): IL as paal's compiles hand it to pyqbe - real functions, a few dozen lines to
fifty thousand - compiled as paal's backend compiles it, for both of the architectures paal runs on. The assembly
against the golden assembly, and the machine code the pyasm emitters make against its golden hash: qbe's corpus is
small functions written to test one thing each, and says little about what a pass does to a function with twenty
thousand temporaries.
"""
import pytest

from . import golden


@pytest.mark.parametrize('arch', golden.JIT_ARCHES)
def test_jit_asm_matches_golden(jit_case, arch):
    ours = golden.run_jit_asm(jit_case, arch)
    want = golden.read_jit_asm(jit_case, arch)
    if ours != want:
        a, b = ours.splitlines(), want.splitlines()
        n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        raise AssertionError(
            f'{golden.jit_case_name(jit_case)} ({arch}): the assembly differs from line {n + 1} '
            f'({len(a)} lines, golden {len(b)}):\n  ours:   {a[n] if n < len(a) else "<end>"!r}\n'
            f'  golden: {b[n] if n < len(b) else "<end>"!r}')


@pytest.mark.parametrize('arch', golden.JIT_ARCHES)
def test_jit_code_matches_golden(jit_case, arch):
    assert golden.run_jit_code(jit_case, arch) == golden.read_jit_code()[golden.jit_code_key(jit_case, arch)]
