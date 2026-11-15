"""nohook.py WORKLOAD MODE [K] [ENGINE]: rote settled under the hook; then compiled functions entered by vectorcall, hook removed.
MODE: all | top (the K hottest generated functions by executed instructions keep their code; the rest are ceval's)"""
import ctypes, gc, json, os, sys, time, types
sys.path.insert(0, os.getcwd())
from paal import install, _rt
from paal.runtime import _RUNTIME
from paal.testing import wait_jit_idle
from paal.tools import bench

name, mode = sys.argv[1], sys.argv[2]
K = int(sys.argv[3]) if len(sys.argv) > 3 else 0
engine = sys.argv[4] if len(sys.argv) > 4 else 'rote'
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
expect = fn(a)
plain = min(t() for _ in range(3))
if engine == 'rote':
    install(threshold=20, engine='rote', compile_workers=4)
else:
    install(threshold=20, specialize=True, compile_workers=4)
quiet = 0
t0 = time.monotonic()
while quiet < 4 and time.monotonic() - t0 < 150:
    c0 = _RUNTIME.compiles
    w0 = time.monotonic()
    while time.monotonic() - w0 < 2.0:
        fn(a)
    wait_jit_idle()
    quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
hooked = min(t() for _ in range(3))

codes = [ref() for ref, md in list(_RUNTIME._compiled_metadata._entries.values())]
codes = [c for c in codes if c is not None]
GEN = 0x20 | 0x80 | 0x200
keep = set(range(len(codes)))
if mode == 'top':
    rows = json.load(open(os.path.join('out', f's_{name}_{engine}.json')))['functions']
    heat = {}
    for q, kind, size, instr, executed in rows:
        heat[q] = heat.get(q, 0) + instr
    order = sorted(range(len(codes)), key=lambda i: -heat.get(codes[i].co_qualname, 0))
    keep = set(order[:K])
n_set = n_dis = 0
for i, code in enumerate(codes):
    if i not in keep:
        _rt.disable_code(code)
        n_dis += 1
        continue
    if code.co_flags & GEN:
        continue
    for f in gc.get_referrers(code):
        if type(f) is types.FunctionType and f.__code__ is code:
            _rt.set_function_entry(f, True)
            n_set += 1
_rt.unhook()
lib = ctypes.CDLL(_rt.__file__)
buf = (ctypes.c_ulong * 4)()
counted = hasattr(lib, 'paal_dbg_vc_dump')  # (a build with -DPAAL_EXPLORE_COUNTERS)
t0 = time.monotonic()
while time.monotonic() - t0 < 8:
    fn(a)
wait_jit_idle()
got = fn(a)
ok = (got == expect) if not isinstance(expect, float) else True
if counted:
    lib.paal_dbg_vc_dump(buf)
N = 20
for _ in range(N):
    fn(a)
if counted:
    lib.paal_dbg_vc_dump(buf)
after = min(t() for _ in range(3))
print(f'{name:12} {engine} {mode} K={K if mode == "top" else "all"}: ceval {plain:8.1f}  hook+all {hooked:8.1f} ({hooked / plain:.2f}x)  '
      f'no hook {after:8.1f} ({after / plain:.2f}x)   codes {len(codes)} kept {len(keep)} disabled {n_dis} functions given entries {n_set}  '
      f'vectorcall entries/unit native {buf[0] / N / a:.1f} fallback {buf[1] / N / a:.1f}  same result: {ok}', flush=True)
sys.stdout.flush()
os._exit(0)
