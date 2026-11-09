"""
The composition suite (docs/45) as a differential test: each whole program, its `work` driven to the optimizing tier
(its callees tier up on the way), must give the interpreter's answer - and keep giving it.
"""
import time

import pytest

from .. import get_compiled_metadata
from ..testing import jit_session
from ..testing import native_backend
from ..tools import bench
from ..tools.bench_game import GAME_WORKLOADS


##


@pytest.mark.parametrize('name', sorted(GAME_WORKLOADS))
def test_game_program_matches_the_interpreter(name: str) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    src, arg = GAME_WORKLOADS[name]
    ref, ref_arg = bench._make(src, arg)  # noqa: SLF001
    expected = ref(ref_arg)
    fn, a = bench._make(src, arg)  # noqa: SLF001  (built before the JIT is on: see bench._bench_jit)
    with jit_session(threshold=1, specialize=True):
        bench._wait(fn, kind='optimized', arg=a)  # noqa: SLF001
        for _ in range(3):
            assert fn(a) == expected
        if name in ('ray_dc', 'ray_nt'):
            # the vectors are constructed directly (docs/45): a regression guard for the composition's main win
            scale = fn.__globals__['Vec'].scale
            deadline = time.monotonic() + 60.0
            while (get_compiled_metadata(scale) or {}).get('kind') != 'optimized' and time.monotonic() < deadline:
                fn(a)
            assert (get_compiled_metadata(scale) or {}).get('record_ctors'), get_compiled_metadata(scale)
