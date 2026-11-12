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


def _triple(n):  # noqa: ANN001, ANN202
    total = 0
    for i in range(n):
        total += i * 3
    return total


def test_what_one_session_compiled_the_next_reuses_as_it_is() -> None:
    # The reason `bench real` runs each column in a process of its own (docs/59). A compiled result is
    # session-independent (rt.cc, paal_rt_get_or_create_code_state): code a baseline session compiled is still that
    # baseline code under a later optimizing session, and never tiers up. A benchmark's workloads are fresh code
    # objects per column; a library a real program imports is not - in one process the "optimizing" column of a real
    # program timed the baseline column's code, and printed the baseline's number.
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with jit_session(threshold=1):
        deadline = time.monotonic() + 30.0
        while (get_compiled_metadata(_triple) or {}).get('kind') != 'baseline' and time.monotonic() < deadline:
            _triple(50)
        assert (get_compiled_metadata(_triple) or {}).get('kind') == 'baseline'
    with jit_session(threshold=1, specialize=True):
        for _ in range(400):
            _triple(50)
        wait_jit_idle(timeout=30.0)
        for _ in range(400):
            _triple(50)
        wait_jit_idle(timeout=30.0)
        assert (get_compiled_metadata(_triple) or {}).get('kind') == 'baseline'


def test_each_column_of_a_real_program_runs_in_its_own_process(monkeypatch, capsys) -> None:  # noqa: ANN001
    if 'http_ping' not in REAL_WORKLOADS:
        pytest.skip('needs the omcore dev dependency')
    if not native_backend():
        pytest.skip('no native backend for this arch')
    asked: list[tuple[str, str, tuple[str, ...]]] = []

    def column(suite: str, name: str, names):  # noqa: ANN001, ANN202
        asked.append((suite, name, tuple(names)))
        ns = {'ceval': 1000.0, 'baseline': 1600.0, 'opto': 700.0}[name]
        busy = ['http_ping'] if name == 'baseline' else []
        return bench._Column({'http_ping': ns}, {'http_ping': 12.0}, busy)  # noqa: SLF001

    def in_process(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        raise AssertionError('a real program measured in the process that prints the table')

    monkeypatch.setattr(bench, '_column_in_own_process', column)
    monkeypatch.setattr(bench, '_bench_jit', in_process)
    monkeypatch.setattr(bench, '_bench_ceval', in_process)
    bench.main(['real'])
    assert asked == [('real', 'ceval', ()), ('real', 'baseline', ()), ('real', 'opto', ())]
    out = capsys.readouterr().out
    assert '1.60x' in out and '0.70x' in out
    assert 'opto measured 12 s after install' in out
    assert 'baseline measured 12 s after install - STILL COMPILING' in out
