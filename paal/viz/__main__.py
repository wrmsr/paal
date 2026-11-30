"""
CLI for `paal.viz`: inspect Python functions, replay saved black-box JSON traces, or run a live JIT demo and emit
a self-contained zero-dependency HTML report.

Examples:
    python -m paal.viz --demo -o paal_viz.html
    python -m paal.viz mypkg.mymod:hot_fn --arch arm64 -o hot_fn.html
    python -m paal.viz --trace jit_trace.json -o report.html
"""
import argparse
import importlib
import sys
import time
import typing as ta

import paal
from paal import _rt
from paal.runtime import is_runtime_idle

from .capture import FunctionView
from .capture import capture_function
from .html import write_report
from .trace import JitTrace


##


def _wait_idle(timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_runtime_idle() and _rt.get_compile_queue_length() == 0:
            time.sleep(0.01)
            if is_runtime_idle() and _rt.get_compile_queue_length() == 0:
                return
        time.sleep(0.01)


def _resolve_target(spec: str) -> object:
    if ':' not in spec:
        raise ValueError(f'target must be module:attr (got {spec!r})')
    mod_name, attr_path = spec.split(':', 1)
    obj: ta.Any = importlib.import_module(mod_name)
    for part in attr_path.split('.'):
        obj = getattr(obj, part)
    return obj


def _run_demo(arch: str | None) -> tuple[list[FunctionView], JitTrace]:
    class _Vec2:
        def __init__(self, x: int, y: int) -> None:
            self.x = x
            self.y = y

        def dot(self, ox: int, oy: int) -> int:
            return self.x * ox + self.y * oy

    def _leaf_mix(a: int, b: int) -> int:
        return (a * 31 + b) ^ (a >> 2)

    def _sum_squares(n: int) -> int:
        acc = 0
        for i in range(n):
            acc += _leaf_mix(i, i + 1)
        return acc

    def _dot_loop(n: int) -> int:
        v = _Vec2(3, 5)
        acc = 0
        for i in range(n):
            acc += v.dot(i, i + 1)
        return acc

    installed = paal.is_installed()
    if not installed:
        paal.install(threshold=2)
    try:
        with JitTrace() as trace:
            for _ in range(16):
                _leaf_mix(7, 11)
                _sum_squares(200)
                _dot_loop(200)
                _wait_idle()
            trace.snapshot_deopts(include_zero=True)
        views = [
            capture_function(_leaf_mix, arch=arch),
            capture_function(_sum_squares, arch=arch),
            capture_function(_dot_loop, arch=arch),
            capture_function(_Vec2.dot, arch=arch),
        ]
        return views, trace
    finally:
        if not installed:
            paal.shutdown()


def main(argv: ta.Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog='python -m paal.viz', description='Generate a static HTML JIT inspector report.')
    ap.add_argument('targets', nargs='*', help='Function targets as module:qualname (e.g. pkg.mod:func).')
    ap.add_argument('-o', '--output', required=True, help='Output HTML path.')
    ap.add_argument('--arch', choices=('amd64', 'arm64'), default=None, help='Target architecture for QBE/ASM.')
    ap.add_argument('--trace', default=None, help='Path to a saved JitTrace JSON file to render.')
    ap.add_argument('--demo', action='store_true', help='Run a small live JIT demo and render its report.')
    ap.add_argument('--title', default='paal JIT Inspector', help='HTML page title.')
    ap.add_argument('--no-frameless', action='store_true', help='Skip frameless QBE/ASM capture.')
    args = ap.parse_args(argv)

    views: list[FunctionView] = []
    trace: JitTrace | None = None

    if args.demo:
        views, trace = _run_demo(args.arch)
    else:
        if args.trace:
            trace = JitTrace.load(args.trace)
        for spec in args.targets:
            fn = _resolve_target(spec)
            views.append(capture_function(fn, arch=args.arch, include_frameless=not args.no_frameless))

    if not views and trace is None:
        ap.error('provide one or more module:func targets, --trace <json>, or --demo')

    out = write_report(args.output, views, trace=trace, title=args.title)
    ev_n = len(trace.events) if trace is not None else 0
    print(f'wrote {out} ({len(views)} function(s), {ev_n} trace event(s))')  # noqa: T201
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
