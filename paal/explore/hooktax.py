"""hooktax.py WORKLOAD : time under plain ceval, then with paal's eval-frame hook installed and nothing ever compiled."""
import os, sys, time
sys.path.insert(0, os.getcwd())
from paal import install, uninstall
from paal.tools import bench
from paal.tools.bench_real import REAL_WORKLOADS
name = sys.argv[1]
src, arg = REAL_WORKLOADS[name]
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
install(threshold=10**9, engine='rote')
for _ in range(300):
    fn(a)
hooked = min(t() for _ in range(3))
print(f'{name:12} plain ceval {plain:8.1f} us   under the hook, nothing compiled {hooked:8.1f} us   {hooked / plain:.2f}x', flush=True)
