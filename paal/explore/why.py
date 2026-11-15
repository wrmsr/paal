import ctypes, os, sys, time
sys.path.insert(0, os.getcwd())
from paal import install, _rt
from paal.runtime import _RUNTIME
from paal.testing import wait_jit_idle
from paal.tools import bench
name = sys.argv[1]
src, arg = bench.SUITES[sys.argv[2] if len(sys.argv) > 2 else 'real'][name]
fn, a = bench._make(src, arg)
for _ in range(100):
    fn(a)
install(threshold=20, engine='rote', compile_workers=4)
quiet = 0
while quiet < 3:
    c0 = _RUNTIME.compiles
    t = time.monotonic()
    while time.monotonic() - t < 2:
        fn(a)
    wait_jit_idle()
    quiet = quiet + 1 if _RUNTIME.compiles == c0 else 0
lib = ctypes.CDLL(_rt.__file__)
buf = (ctypes.c_ulong * 16)()
lib.paal_dbg_dump(buf)
N = 20
for _ in range(N):
    fn(a)
lib.paal_dbg_dump(buf)
names = ['not a function', 'tls disabled', 'no hot code state', 'exact_args mismatch', 'no stack space', 'not READY',
         'monitoring', 'no entry', 'tier-up armed', 'call_stats', 'recursion', 'FAST PATH', '(not a function: bound method)']
for i, n in enumerate(names):
    if buf[i]:
        print(f'  {n:32} {buf[i] / N / a:9.1f} per unit')
