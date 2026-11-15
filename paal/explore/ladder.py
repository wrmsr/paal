"""ladder.py WORKLOAD K [CALLS] : interpreter -> rote with recording -> optimizing tier, no hook (docs/70).

The K functions that executed the most bytecode are (1) compiled by rote with the baseline tier's recording on its
unspecialized paths (paal.rote.compiler.RECORD) and run for CALLS calls of the workload, then (2) compiled by the
optimizing tier from the interpreter's caches merged with what was recorded (paal.explore.cachefed). Run from the
repository root on the experiment branch."""
import collections, os, sys, time
sys.path.insert(0, os.getcwd())
from paal import install, _rt
from paal.api import get_code_state
from paal.explore import cachefed
from paal.feedback import feedback_of
from paal.rote import compiler as rote_compiler
from paal.rote import snapshot
from paal.compiler import CompileFailure
from paal.runtime import _RUNTIME
from paal.tools import bench

name = sys.argv[1]
K = int(sys.argv[2])
CALLS = int(sys.argv[3]) if len(sys.argv) > 3 else 30
src, arg = bench.SUITES['real'][name]
fn, a = bench._make(src, arg)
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

mon = sys.monitoring
heat = collections.Counter()
def on_instr(code, offset):
    heat[code] += 1
mon.use_tool_id(3, 'ladder')
mon.register_callback(3, mon.events.INSTRUCTION, on_instr)
mon.set_events(3, mon.events.INSTRUCTION)
fn(a)
mon.set_events(3, 0)
mon.free_tool_id(3)
for _ in range(400):
    fn(a)

tables = cachefed.Tables().scan()
if '--merge-all' in sys.argv:
    cachefed.MERGE = 'all'
if '--merge-callees' in sys.argv:
    cachefed.MERGE_CALLEES = True
by_addr = {} if '--no-resolve' in sys.argv else {id(c): c for c in heat}  # the code objects seen running: what a recorded callee address may resolve to
order = [c for c, _ in heat.most_common() if not (c.co_flags & cachefed._GENERATOR_FLAGS) and c in tables.by_code]
picked = order[:K]
# the caches as the interpreter left them, before anything is given an entry (cachefed.compile_function, `caches`)
caches = None if '--no-snapshot' in sys.argv else cachefed.snapshot(heat, tables)

# stage 1: rote, recording
rote_compiler.RECORD = True
t0 = time.monotonic()
staged = []
for code in picked:
    res = rote_compiler.compile_code(code, snapshot.take(code), metadata={'recompiles': 0})
    if isinstance(res, CompileFailure):
        continue
    with _RUNTIME._lock:
        _RUNTIME._compiled_metadata[code] = res.metadata
    _rt.attach_code(code, res.mem, 0, res.metadata, 0, False)
    for f in tables.by_code[code]:
        _rt.set_function_entry(f, True)
    staged.append(code)
s1 = time.monotonic() - t0
for _ in range(CALLS):
    fn(a)
ok1 = fn(a) == expect
recording = min(t(5) for _ in range(2))
recorded = {code: feedback_of(_RUNTIME._compiled_metadata.get(code)) for code in staged}
used = {} if '--ignore-recording' in sys.argv else recorded  # (the stage run, its recording unused: a control)
nsites = sum(len(fb.sites) for fb in recorded.values() if fb is not None)
observed = sum(
    1 for fb in recorded.values() if fb is not None
    for site in fb.readout(resolve_code=by_addr.get).values() if any(o.state != 'unobserved' for o in site.operands))

# stage 2: the optimizing tier, from the caches and the recording
t0 = time.monotonic()
done = [cachefed.compile_function(c, tables, recorded=used.get, resolve_code=by_addr.get, caches=caches) for c in staged]
s2 = time.monotonic() - t0
ok = [d for d in done if d.failure is None]
given_up, seen = {}, {}
withdrawn = 0
for _ in range(4):  # (the runtime's storm recompiles, by hand: a plan that deopts every time is withdrawn)
    for _ in range(40):
        fn(a)
    n = cachefed.withdraw_stormed([d.code for d in ok], tables, given_up, seen, recorded=used.get, resolve_code=by_addr.get, caches=caches)
    withdrawn += n
    if not n:
        break
print('   given up:', {c.co_qualname: sorted(v) for c, v in given_up.items()}, flush=True)
for _ in range(300):
    fn(a)
ok2 = fn(a) == expect
d0 = sum(get_code_state(d.code)['deopts'] for d in ok)
for _ in range(20):
    fn(a)
d1 = sum(get_code_state(d.code)['deopts'] for d in ok)
after = min(t() for _ in range(3))
print(f'{name:12} K={K:3}: interpreter {plain:8.1f} us | rote+recording {recording:8.1f} us ({recording / plain:.2f}x), '
      f'{len(staged)} compiled in {s1:.1f} s, {observed} of {nsites} sites observed in {CALLS} calls, same result: {ok1} | '
      f'optimizing {after:8.1f} us ({after / plain:.2f}x), {len(ok)} compiled ({len(done) - len(ok)} failed) in {s2:.1f} s, '
      f'deopts/unit {(d1 - d0) / 20 / a:.1f}, {withdrawn} storm recompiles, same result: {ok2}', flush=True)
if '-v' in sys.argv:
    import dis
    for d in done:
        if d.failure is not None:
            print('   failed:', d.code.co_qualname, d.failure)
    for d in sorted(ok, key=lambda d: -get_code_state(d.code)['deopts'])[:6]:
        st = get_code_state(d.code)
        print('   ', d.code.co_qualname, {k: v for k, v in st.items() if 'deopt' in k})
        if not st['deopts']:
            continue
        ins = {i.offset: i for i in dis.get_instructions(d.code)}
        rec = recorded[d.code].readout(resolve_code=by_addr.get) if recorded.get(d.code) is not None else {}
        cache = cachefed.CacheFeedback(d.code, tables).readout()
        print(f'   deopts {st["deopts"]:6}  {d.code.co_qualname}')
        for off, n in sorted(st['deopt_sites'].items(), key=lambda kv: -kv[1])[:4]:
            i = ins.get(off)
            print(f'        at {off}: {n}  {i.opname if i else "?"} {i.argrepr if i else ""}'
                  f'  cache={[o.state for o in cache[off].operands] if off in cache else None}'
                  f'  recorded={[(o.state, getattr(o.type, "__name__", None), o.code.co_qualname if o.code else None) for o in rec[off].operands] if off in rec else None}')
sys.stdout.flush()
os._exit(0)
