"""
The composition suite (docs/45) as a differential test: each whole program, its `work` driven to the optimizing tier
(its callees tier up on the way), must give the interpreter's answer - and keep giving it.
"""
import pytest

from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import native_backend
from ..tools.bench import bench
from ..tools.bench.bench_game import GAME_WORKLOADS


##


@pytest.mark.parametrize('name', sorted(GAME_WORKLOADS))
def test_game_program_matches_the_interpreter(name: str) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    src, arg = GAME_WORKLOADS[name]
    ref, ref_arg = bench._make(src, arg)  # noqa: SLF001
    expected = ref(ref_arg)
    fn, a = bench._make(src, arg)  # noqa: SLF001  (built before the JIT is on: see bench._bench_jit)
    with jit_session(threshold=1):
        drive_to_optimized(fn, a)
        for _ in range(3):
            assert fn(a) == expected
