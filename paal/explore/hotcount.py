"""hotcount.py WORKLOAD [N] : counting a function's first N entries with sys.monitoring - no eval-frame hook - and what
the program runs at while it counts and after every location has been disabled."""
import collections, os, sys, time
sys.path.insert(0, os.getcwd())
from paal.tools import bench
name = sys.argv[1]
N = int(sys.argv[2]) if len(sys.argv) > 2 else 20
src, arg = bench.SUITES['real'][name]
fn, a = bench._make(src, arg)


def t(rounds=15):
    best = 1e9
    for _ in range(rounds):
        t0 = time.perf_counter(); fn(a); d = time.perf_counter() - t0
        best = min(best, d)
    return best / a * 1e6


for _ in range(200):
    fn(a)
plain = min(t() for _ in range(3))

mon = sys.monitoring
TOOL = 4
mon.use_tool_id(TOOL, 'hot')
counts = collections.Counter()
hot = []
calls = 0
DISABLE = mon.DISABLE


def on_start(code, offset):
    global calls
    calls += 1
    n = counts[code] = counts[code] + 1
    if n >= N:
        hot.append(code)
        return DISABLE  # this location, for this tool: the interpreter takes the instrumentation off it


mon.register_callback(TOOL, mon.events.PY_START, on_start)
mon.set_events(TOOL, mon.events.PY_START)
t0 = time.perf_counter()
fn(a)
first = (time.perf_counter() - t0) / a * 1e6
c1 = calls
for _ in range(60):
    fn(a)
c2 = calls
for _ in range(300):  # (the interpreter specializes again what instrumenting un-specialized)
    fn(a)
c3 = calls
after = min(t() for _ in range(3))
c4 = calls
print(f'{name:12} N={N}: interpreter {plain:8.1f} us; first call while counting {first:8.1f} us ({first / plain:.2f}x); '
      f'callbacks: {c1 / a:.0f}/unit in the first call, {(c2 - c1) / 60 / a:.1f}/unit over the next 60, '
      f'{(c4 - c3) / 45 / a:.2f}/unit settled; hot functions {len(hot)}; settled, events still on: {after:8.1f} us ({after / plain:.2f}x)')
