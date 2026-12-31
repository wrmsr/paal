import json
import pathlib
import re
import subprocess
import sys
import time

from ... import _rt
from ... import api
from ...compiler import CompileFailure
from ...runtime import _RUNTIME
from ...runtime import RuntimeTraceEvent
from ...runtime import add_runtime_trace_listener
from ...runtime import is_runtime_idle
from ...runtime import remove_runtime_trace_listener
from .. import FunctionView
from .. import JitTrace
from .. import capture_function
from .. import capture_session
from .. import render_html
from .. import write_report
from ..__main__ import main as viz_main


##


def _wait_idle(timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_runtime_idle() and _rt.get_compile_queue_length() == 0:
            time.sleep(0.01)
            if is_runtime_idle() and _rt.get_compile_queue_length() == 0:
                return
        time.sleep(0.01)


def _sample_leaf(a: int, b: int) -> int:
    return (a * 7 + b) ^ (a >> 1)


def _sample_loop(n: int) -> int:
    s = 0
    for i in range(n):
        s += _sample_leaf(i, i + 1)
    return s


class _Point:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y

    def norm2(self) -> int:
        return self.x * self.x + self.y * self.y


def _sample_method_loop(n: int) -> int:
    p = _Point(3, 4)
    total = 0
    for _ in range(n):
        total += p.norm2()
    return total


def _extract_embedded_json(html_text: str) -> dict:
    m = re.search(
        r'<script id="paal-viz-data" type="application/json">(.*?)</script>',
        html_text,
        flags=re.DOTALL,
    )
    assert m is not None
    raw = m.group(1).replace('<\\/', '</').replace('<\\!--', '<!--')
    return json.loads(raw)


def test_viz_not_eagerly_imported_by_paal() -> None:
    proc = subprocess.run(
        [sys.executable, '-c', 'import sys, paal; assert "paal.viz" not in sys.modules'],
        check=True,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0


def test_capture_function_offline_and_cross_arch() -> None:
    def _simple_identity(x: int) -> int:
        return x

    for arch in ('amd64', 'arm64'):
        view = capture_function(_sample_leaf, arch=arch)
        assert view.qualname == '_sample_leaf'
        assert view.arch == arch
        assert not view.error
        assert 'def _sample_leaf' in view.source
        assert 'BINARY_OP' in view.bytecode
        assert view.hir.strip()
        assert 'function ' in view.qbe_il
        assert view.asm.strip()
        assert view.code_bytes > 0
        assert len(view.qbe_blocks) >= 1
        assert len(view.asm_blocks) >= 1
        if arch == 'amd64':
            assert 'ret' in view.asm
        else:
            assert 'ret' in view.asm and ('stp' in view.asm or 'add' in view.asm)

        fl_view = capture_function(_simple_identity, arch=arch)
        assert fl_view.frameless_qbe_il
        assert fl_view.frameless_asm
        assert fl_view.frameless_bytes > 0

        rt = FunctionView.from_dict(view.to_dict())
        assert rt == view


def test_live_trace_capture_and_roundtrip(tmp_path: pathlib.Path) -> None:
    def _local_leaf(x: int) -> int:
        return x * 3 + 1

    def _local_loop(n: int) -> int:
        acc = 0
        for i in range(n):
            acc += _local_leaf(i)
        return acc

    was_installed = api.is_installed()
    if not was_installed:
        api.install(threshold=2)
    try:
        before_listeners = len(_RUNTIME._trace_listeners)  # noqa: SLF001
        with JitTrace() as trace:
            assert len(_RUNTIME._trace_listeners) == before_listeners + 1  # noqa: SLF001
            for _ in range(16):
                assert _local_loop(60) == sum(i * 3 + 1 for i in range(60))
                assert _sample_method_loop(40) == 40 * 25
                _wait_idle()
            snaps = trace.snapshot_deopts(include_zero=True)
            assert snaps
        # Listener must be cleanly removed on context exit.
        assert len(_RUNTIME._trace_listeners) == before_listeners  # noqa: SLF001

        compiled = [e for e in trace.events if e.kind == 'compiled']
        assert compiled
        names = {e.qualname for e in compiled}
        assert any('_local_loop' in n for n in names)
        assert any(e.tier == 'optimizing' for e in compiled)

        # JSON save / load round-trip.
        trace_path = trace.save(tmp_path / 'trace.json')
        loaded = JitTrace.load(trace_path)
        assert loaded.events == trace.events
        assert loaded.meta['format_version'] == trace.meta['format_version']
        assert loaded.summary() == trace.summary()

        # Live FunctionView + frameless capture + capture_session.
        v_leaf = capture_function(_local_leaf)
        assert not v_leaf.error
        assert v_leaf.tier == 'optimizing'
        assert v_leaf.frameless_qbe_il
        assert v_leaf.frameless_asm
        assert v_leaf.frameless_bytes > 0

        v_loop = capture_function(_local_loop)
        assert not v_loop.error
        assert v_loop.tier == 'optimizing'
        assert v_loop.typed > 0
        assert v_loop.has_loop
        assert v_loop.qbe_il
        assert v_loop.asm

        v_meth = capture_function(_sample_method_loop)
        assert not v_meth.error
        assert v_meth.guards

        session_views = capture_session(codes=[_local_loop.__code__, _local_leaf.__code__])
        assert len(session_views) == 2

        # Render self-contained HTML report with views + trace.
        out_html = write_report(tmp_path / 'report.html', session_views, trace=loaded, title='Test </script> Report')
        text = out_html.read_text(encoding='utf-8')
        assert text.startswith('<!DOCTYPE html>')
        assert 'http://' not in text
        assert 'https://' not in text
        assert '&lt;/script&gt;' in text
        parsed = _extract_embedded_json(text)
        assert len(parsed['views']) == 2
        assert len(parsed['trace']['events']) == len(loaded.events)
    finally:
        if not was_installed:
            api.shutdown()


def test_render_html_edge_cases_and_escaping() -> None:
    def _tricky() -> str:
        return '</script><!--oops-->'

    view = capture_function(_tricky)
    html_text = render_html([view], title='Escaping </script> & <test>')
    assert 'http://' not in html_text
    assert 'https://' not in html_text
    parsed = _extract_embedded_json(html_text)
    assert parsed['views'][0]['qualname'].endswith('._tricky')
    assert '</script>' in parsed['views'][0]['source']
    # Syntax highlighters must tokenize raw lines in a single pass so emitted `<span class="tok-...">`
    # markup can never be re-matched by later regex replacements (e.g. matching `class` as a QBE op).
    assert '<script type="module">\n// @ts-check' in html_text
    assert 'function highlightTokens(' in html_text
    assert 'out = out.replace(' not in html_text
    assert 'rest = rest.replace(' not in html_text


def test_cli_demo_target_and_trace(tmp_path: pathlib.Path) -> None:
    demo_html = tmp_path / 'demo.html'
    assert viz_main(['--demo', '-o', str(demo_html)]) == 0
    demo_text = demo_html.read_text(encoding='utf-8')
    assert 'http://' not in demo_text
    assert 'https://' not in demo_text
    parsed_demo = _extract_embedded_json(demo_text)
    assert len(parsed_demo['views']) == 4
    assert len(parsed_demo['trace']['events']) >= 1

    # Render from saved trace JSON alone.
    trace_json = tmp_path / 'saved_trace.json'
    trace_json.write_text(json.dumps(parsed_demo['trace']), encoding='utf-8')
    trace_html = tmp_path / 'trace_only.html'
    assert viz_main(['--trace', str(trace_json), '-o', str(trace_html)]) == 0
    parsed_tr = _extract_embedded_json(trace_html.read_text(encoding='utf-8'))
    assert parsed_tr['views'] == []
    assert len(parsed_tr['trace']['events']) == len(parsed_demo['trace']['events'])

    # Render an offline cross-arch target via module:attr.
    fn_html = tmp_path / 'fn_arm64.html'
    assert viz_main(['paal.viz.tests.test_viz:_sample_loop', '--arch', 'arm64', '-o', str(fn_html)]) == 0
    parsed_fn = _extract_embedded_json(fn_html.read_text(encoding='utf-8'))
    assert len(parsed_fn['views']) == 1
    assert parsed_fn['views'][0]['arch'] == 'arm64'


def test_trace_failed_event_and_listener_isolation() -> None:
    def _bad_listener(event: RuntimeTraceEvent) -> None:
        raise RuntimeError('boom')

    add_runtime_trace_listener(_bad_listener)
    try:
        with JitTrace() as trace:
            _RUNTIME._notify_trace(RuntimeTraceEvent(  # noqa: SLF001
                'failed',
                _sample_leaf.__code__,
                CompileFailure(reason='unsupported_opcode', detail='demo detail', instructions=()),
            ))
        assert len(trace.events) == 1
        ev = trace.events[0]
        assert ev.kind == 'failed'
        assert ev.reason == 'unsupported_opcode'
        assert ev.detail == 'demo detail'
        assert trace.summary()['failed'] == 1
        views = trace.capture_views(limit=4)
        assert len(views) == 1
        assert views[0].qualname == '_sample_leaf'
    finally:
        remove_runtime_trace_listener(_bad_listener)
