"""Differential checks for the real workloads and their benchmark harness."""
import time

import pytest

from .. import get_compiled_metadata
from ..runtime import _RUNTIME
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle
from ..tools.bench import bench
from ..tools.bench.bench_real import REAL_WORKLOADS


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
    del ref, ref_arg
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

    from ..tools.bench.bench_real.workloads import minitui_pdcmark

    chunks = minitui_pdcmark._chunks(32 * 1024)
    document = ''.join(chunks)
    assert len(document.encode('ascii')) == 32 * 1024
    assert len({len(c) for c in chunks}) > 1
    assert chunks == minitui_pdcmark._chunks(32 * 1024)
    expected = parse_markdown_with(get_markdown_stream('pdcmark'), document)
    assert minitui_pdcmark.make_work()(1) == [expected]


def test_astvm_workload_matches_cpython() -> None:
    pytest.importorskip('omxtra.astvm')
    import builtins
    import types

    from ..tools.bench.bench_real.workloads import astvm as astvm_workload

    assert 'astvm' in REAL_WORKLOADS

    rules_mod = types.ModuleType('rules')
    exec(astvm_workload._RULES_SOURCE, rules_mod.__dict__)

    config_mod = types.ModuleType('config')
    config_mod.__dict__.update({'tax_pct': 8, 'discounts': {'vip': 15, 'bulk': 10}, 'threshold': 100})

    real_import = builtins.__import__
    fake_mods = {'rules': rules_mod, 'config': config_mod}

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: A002, ANN001, ANN202
        if name in fake_mods:
            return fake_mods[name]
        return real_import(name, globals, locals, fromlist, level)

    catalog = astvm_workload._catalog_for(0)
    audit_log: list[str] = []

    def lookup_price(sku: str) -> dict[str, int]:
        if sku not in catalog:
            raise LookupError(sku)
        return catalog[sku]

    class Audit:
        def record(self, item: str) -> None:
            audit_log.append(item)

        def __enter__(self):
            return self

        def __exit__(self, cls, exc, tb):  # noqa: ANN001
            audit_log.append('exit-exc' if exc is not None else 'exit')
            return False

    ns: dict[str, object] = {
        '__builtins__': {**builtins.__dict__, '__import__': fake_import},
        'audit': Audit(),
        'lookup_price': lookup_price,
        'batch': astvm_workload._batch_for(0),
    }
    exec(astvm_workload._GUEST_PROGRAM, ns)

    fn = astvm_workload.make_work()
    first = fn(1)
    assert first == fn(1)

    summary, score_res, _eval_res, branch_a, branch_b, steps_used, audit_count = first[0]
    assert summary == ns['summary']
    rows = [{'qty': i + 1, 'weight': 4} for i in range(4)]
    assert score_res == ns['score_batch'](rows, rows, bonus=2)  # type: ignore[operator]
    assert audit_count == len(audit_log)
    assert branch_a[:4] == (10, 25, 38, None)
    assert branch_b[:4] == (29, -20, 43, None)
    assert steps_used > 0
