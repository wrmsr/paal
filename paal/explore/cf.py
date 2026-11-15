"""cf.py WORKLOAD K : no hook, no baseline tier - the K hottest functions compiled by the optimizing tier from the
interpreter's inline caches (paal.explore.cachefed), entered by vectorcall. Run from the experiment worktree."""
import collections, os, sys, time, types
sys.path.insert(0, os.getcwd())
from paal import install, _rt
from paal.api import get_code_state
from paal.explore import cachefed
from paal.tools import bench

name = sys.argv[1]
K = int(sys.argv[2])
suite = sys.argv[3] if len(sys.argv) > 3 else 'real'
src, arg = bench.SUITES[suite][name]
fn, a = bench._make(src, arg)

# the session's state (code memory, code states), and no hook: the interpreter is CPython's own from here on
install(threshold=10 ** 9, specialize=True)
_rt.unhook()
from paal.runtime import _RUNTIME as _R
_R.shutdown()  # (the compile threads: rote's code asks the session for a look when it wants a recompile,
#  and here nothing but this script may attach code)


def t(rounds=15):
    best = 1e9
    for _ in range(rounds):
        t0 = time.perf_counter(); fn(a); d = time.perf_counter() - t0
        best = min(best, d)
    return best / a * 1e6


for _ in range(200):
    fn(a)
expect = fn(a)
plain = min(t() for _ in range(3))

# which functions are hot: bytecode instructions executed, by code object (one monitored call)
mon = sys.monitoring
TOOL = 3
mon.use_tool_id(TOOL, 'cf')
heat = collections.Counter()
def on_instr(code, offset):
    heat[code] += 1
mon.register_callback(TOOL, mon.events.INSTRUCTION, on_instr)
mon.set_events(TOOL, mon.events.INSTRUCTION)
fn(a)
mon.set_events(TOOL, 0)
mon.free_tool_id(TOOL)
for _ in range(400):  # (the interpreter specializes again what the monitoring un-specialized)
    fn(a)

tables = cachefed.Tables().scan()
order = [c for c, _ in heat.most_common() if not (c.co_flags & cachefed._GENERATOR_FLAGS) and c in tables.by_code]
picked = order[:K]
covered = sum(heat[c] for c in picked) / max(1, sum(heat.values()))
t0 = time.monotonic()
caches = cachefed.snapshot(heat, tables)  # (before anything is given an entry: see compile_function)
done = [cachefed.compile_function(c, tables, caches=caches) for c in picked]
if '--twice' in sys.argv:  # (a control: every function compiled again, its callees now all compiled)
    done = [cachefed.compile_function(c, tables, caches=caches) for c in picked]
wall = time.monotonic() - t0
ok = [d for d in done if d.failure is None]
bad = [d for d in done if d.failure is not None]
given_up, seen = {}, {}
withdrawn = 0
for _ in range(4):  # (the runtime's storm recompiles, by hand: a plan that deopts every time is withdrawn)
    for _ in range(40):
        fn(a)
    n = cachefed.withdraw_stormed([d.code for d in ok], tables, given_up, seen, caches=caches)
    withdrawn += n
    if not n:
        break
print('   given up:', {c.co_qualname: sorted(v) for c, v in given_up.items()}, flush=True)
for _ in range(300):
    fn(a)
got = fn(a)
same = (got == expect)
d0 = sum(get_code_state(d.code)['deopts'] for d in ok)
N = 20
for _ in range(N):
    fn(a)
d1 = sum(get_code_state(d.code)['deopts'] for d in ok)
after = min(t() for _ in range(3))
print(f'{name:12} K={K:3}: ceval {plain:8.1f} us  cache-fed opto {after:8.1f} us ({after / plain:.2f}x)  '
      f'compiled {len(ok)} failed {len(bad)} in {wall:.1f} s  bytecode covered {covered * 100:.0f}%  '
      f'deopts/unit {(d1 - d0) / N / a:.1f}  storm recompiles {withdrawn}  same result: {same}', flush=True)
if '-v' in sys.argv:
    for d in bad:
        print('   failed:', d.code.co_qualname, d.failure)
    worst = sorted(ok, key=lambda d: -get_code_state(d.code)['deopts'])[:8]
    for d in worst:
        print('   deopts:', d.code.co_qualname, get_code_state(d.code)['deopts'], get_code_state(d.code).get('deopt_sites'))
sys.stdout.flush()
os._exit(0)
