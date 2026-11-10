"""
Real code under the JIT (docs/48): x/http_server_ping_sync.py's per-connection path - omcore's pipeline driver,
HTTP decoder, the ping handler, the encoder - run until the hot parts of it are compiled, every response equal to
the interpreter's. Skipped without the omcore dev dependency.
"""
import time

import pytest

from .. import get_compiled_metadata
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle
from ..tools import bench
from ..tools.bench_real import REAL_WORKLOADS


##


@pytest.mark.parametrize('name', sorted(REAL_WORKLOADS) or ['http_ping'])
def test_real_program_matches_the_interpreter(name: str) -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    if name not in REAL_WORKLOADS:
        pytest.skip('needs the omcore dev dependency')
    src, arg = REAL_WORKLOADS[name]
    ref, ref_arg = bench._make(src, arg)  # noqa: SLF001
    expected = ref(ref_arg)
    fn, a = bench._make(src, arg)  # noqa: SLF001  (built before the JIT is on: see bench._bench_jit)
    # a threshold that compiles the program's hot code - not every library function it touches once - for as long
    # as the budget allows: the compiler is pure Python, and the whole path is some hundreds of functions
    with jit_session(threshold=20, specialize=True):
        deadline = time.monotonic() + 40.0
        while time.monotonic() < deadline:
            assert fn(a) == expected
        wait_jit_idle(timeout=60.0)
        assert fn(a) == expected
        # the JIT was engaged: the workload's own hot functions compiled (the handler, called once per request, may
        # still be queued behind the hot path's tier-ups under a loaded machine - docs/49's queue order)
        one = fn.__globals__['one']
        assert (get_compiled_metadata(one) or {}).get('kind') is not None, 'the request function never compiled'
