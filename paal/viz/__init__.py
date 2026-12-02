"""
Static JIT introspection, black-box event tracing, and zero-dependency HTML visualization for `paal`.

Not imported eagerly by `paal`: import `paal.viz` explicitly (or run `python -m paal.viz`) when inspecting compiled
functions, recording JIT event traces, or emitting self-contained HTML reports.
"""
from .capture import (
    FunctionView,
    capture_function,
    capture_session,
)

from .html import (
    render_html,
    write_report,
)

from .trace import (
    TRACE_FORMAT_VERSION,
    JitEvent,
    JitTrace,
)
