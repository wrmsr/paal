"""Differential checks for the real workloads and their benchmark harness."""
import time

import pytest

from .. import get_compiled_metadata
from ..runtime import _RUNTIME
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
    with jit_session(threshold=20):
        deadline = time.monotonic() + 40.0
        while time.monotonic() < deadline:
            assert fn(a) == expected
        wait_jit_idle(timeout=60.0)
        assert fn(a) == expected
        # the JIT was engaged: something of the program compiled (its own outermost functions may still be queued
        # behind the hot path's tier-ups under a loaded machine - docs/49's queue order)
        assert _RUNTIME.compiles > 0, 'nothing of the program compiled'


def _triple(n):  # noqa: ANN001, ANN202
    total = 0
    for i in range(n):
        total += i * 3
    return total


def test_what_one_session_compiled_the_next_reuses_as_it_is() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with jit_session(threshold=1):
        deadline = time.monotonic() + 30.0
        while (get_compiled_metadata(_triple) or {}).get('kind') != 'hir' and time.monotonic() < deadline:
            _triple(50)
        assert (get_compiled_metadata(_triple) or {}).get('kind') == 'hir'
        first = get_compiled_metadata(_triple)
    with jit_session(threshold=1):
        assert get_compiled_metadata(_triple) is first


def test_each_column_of_a_real_program_runs_in_its_own_process(monkeypatch, capsys) -> None:  # noqa: ANN001
    if 'http_ping' not in REAL_WORKLOADS:
        pytest.skip('needs the omcore dev dependency')
    if not native_backend():
        pytest.skip('no native backend for this arch')
    asked: list[tuple[str, str, tuple[str, ...]]] = []

    def column(suite: str, name: str, names):  # noqa: ANN001, ANN202
        asked.append((suite, name, tuple(names)))
        ns = {'ceval': 1000.0, 'hir': 700.0}[name]
        busy = ['http_ping'] if name == 'hir' else []
        return bench._Column(dict.fromkeys(REAL_WORKLOADS, ns), {'http_ping': 12.0}, busy)  # noqa: SLF001

    def in_process(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        raise AssertionError('a real program measured in the process that prints the table')

    monkeypatch.setattr(bench, '_column_in_own_process', column)
    monkeypatch.setattr(bench, '_bench_jit', in_process)
    monkeypatch.setattr(bench, '_bench_ceval', in_process)
    bench.main(['real'])
    assert asked == [('real', 'ceval', ()), ('real', 'hir', ())]
    out = capsys.readouterr().out
    assert '0.70x' in out
    assert 'hir measured 12 s after install - STILL COMPILING' in out


def test_streamed_markdown_matches_whole_document() -> None:
    pytest.importorskip('omdev.minitui.text.markdown.pdcmark')
    from omdev.minitui.text.markdown.backends import get_markdown_stream
    from omdev.minitui.text.markdown.backends import parse_markdown_with

    from ..tools.bench_real.workloads import minitui_pdcmark

    chunks = minitui_pdcmark._chunks(32 * 1024)
    document = ''.join(chunks)
    assert len(document.encode('ascii')) == 32 * 1024
    assert len({len(c) for c in chunks}) > 1
    assert chunks == minitui_pdcmark._chunks(32 * 1024)
    expected = parse_markdown_with(get_markdown_stream('pdcmark'), document)
    assert minitui_pdcmark.make_work()(1) == [expected]
