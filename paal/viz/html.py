"""
Zero-dependency (`depless`) single-file static HTML generator for `paal.viz`.

Embeds `FunctionView` snapshots and optional `JitTrace` timeline events as inline JSON rendered by self-contained
HTML, CSS, and vanilla JavaScript (loaded from `viz.html`, `viz.css`, and `viz.mjs`) - zero external URLs, CDNs, fonts,
or runtime libraries.
"""
import functools
import html as _html
import json
import os
import pathlib
import typing as ta

from .capture import FunctionView
from .trace import JitTrace


##


_ASSETS_DIR = pathlib.Path(__file__).resolve().parent


@functools.cache
def _read_asset(name: str) -> str:
    return (_ASSETS_DIR / name).read_text(encoding='utf-8')


def _safe_json_for_script(obj: ta.Any) -> str:
    raw = json.dumps(obj, separators=(',', ':'))
    return (
        raw
        .replace('</', '<\\/')
        .replace('<!--', '<\\!--')
        .replace('\u2028', '\\u2028')
        .replace('\u2029', '\\u2029')
    )


def render_html(
        views: ta.Sequence[FunctionView] = (),
        *,
        trace: JitTrace | None = None,
        title: str = 'paal JIT Inspector',
) -> str:
    """Render a self-contained, zero-dependency static HTML report for `views` and optional `trace`."""

    payload = {
        'title': title,
        'views': [v.to_dict() for v in views],
        'trace': trace.to_dict() if trace is not None else None,
    }
    return _read_asset('viz.html').format(
        title=_html.escape(title),
        css=_read_asset('viz.css'),
        data=_safe_json_for_script(payload),
        js=_read_asset('viz.mjs'),
    )


def write_report(
        path: str | os.PathLike[str],
        views: ta.Sequence[FunctionView] = (),
        *,
        trace: JitTrace | None = None,
        title: str = 'paal JIT Inspector',
) -> pathlib.Path:
    """Write a self-contained static HTML JIT report to `path`."""

    out = pathlib.Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(views, trace=trace, title=title), encoding='utf-8')
    return out
