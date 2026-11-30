"""
Static JIT introspection, black-box event tracing, and zero-dependency HTML visualization for `paal`.

Not imported eagerly by `paal`: import `paal.viz` explicitly (or run `python -m paal.viz`) when inspecting compiled
functions, recording JIT event traces, or emitting self-contained HTML reports.
"""
from .capture import FunctionView
from .capture import capture_function
from .capture import capture_session
from .html import render_html
from .html import write_report
from .trace import TRACE_FORMAT_VERSION
from .trace import JitEvent
from .trace import JitTrace


__all__ = [
    'TRACE_FORMAT_VERSION',
    'FunctionView',
    'JitEvent',
    'JitTrace',
    'capture_function',
    'capture_session',
    'render_html',
    'write_report',
]
