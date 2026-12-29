"""
Regression test for multi-worker Vault settling under 1-vCPU oversubscription (`compile_workers=3` on 1 vCPU).

Previously, every 1-ms Vault hit in multi-worker mode bounced through `ScratchRunner` + 5 serialized `CleanRunner`
round-trips + eager `WorkerTextStage` subprocess startup, paying ~111 ms of Linux preemption latency per hop on 1 vCPU
and stalling for tens of seconds. With clean-thread Vault batching, lazy `WorkerTextStage`, and single-round-trip
commits, 40 cached functions settle in a fraction of a second on 1 vCPU with zero unused `paal.mir.worker` spawns.
"""
import json
import os
import subprocess
import sys
import tempfile

import pytest

from .... import _rt
from ....testing import native_backend


##


_BUILD_INFO = _rt.get_build_info()
_SAN = bool(_BUILD_INFO['tsan'] or _BUILD_INFO['asan'] or _BUILD_INFO.get('ubsan'))

_WORKLOAD_SRC = '\n'.join(
    f'def fn_{i}(x):\n'
    f'    t = {i}\n'
    f'    for k in range(x):\n'
    f'        t += (k * {(i % 7) + 1}) ^ x\n'
    f'    return t\n'
    for i in range(40)
)

_POPULATE_DRIVER = r"""
import os, sys, time
import paal
from paal import runtime as prt

cache_dir = sys.argv[1]
src_path = sys.argv[2]
ns = {'__name__': 'v1vcpu_mod', '__file__': src_path}
with open(src_path, 'r', encoding='utf-8') as f:
    src = f.read()
exec(compile(src, src_path, 'exec'), ns)
fns = [ns[f'fn_{i}'] for i in range(40)]

paal.install(
    engine='hir',
    threshold=5,
    compile_workers=2,
    self_accel=False,
    vault=paal.VaultConfig(cache_dir=cache_dir, use_bundled=False),
)
try:
    for _ in range(4):
        for fn in fns:
            for _ in range(40):
                fn(12)
        deadline = time.monotonic() + 60.0
        while not prt._RUNTIME.is_idle() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert prt._RUNTIME.is_idle(), 'populate did not settle'
    eng = prt._RUNTIME._engine
    eng.flush(compact=False)
    assert eng.stats.saved >= 35, eng.stats.snapshot()
finally:
    paal.shutdown()
"""

_RESTART_1VCPU_DRIVER = r"""
import json, os, sys, time
import paal
from paal import runtime as prt
from paal.mir import textstage as ts

cache_dir = sys.argv[1]
src_path = sys.argv[2]
if hasattr(os, 'sched_setaffinity'):
    avail = sorted(os.sched_getaffinity(0))
    if avail:
        os.sched_setaffinity(0, {avail[0]})

worker_starts = [0]
orig_start = ts.WorkerTextStage._start

def _counted_start(self):
    worker_starts[0] += 1
    return orig_start(self)

ts.WorkerTextStage._start = _counted_start

ns = {'__name__': 'v1vcpu_mod', '__file__': src_path}
with open(src_path, 'r', encoding='utf-8') as f:
    src = f.read()
exec(compile(src, src_path, 'exec'), ns)
fns = [ns[f'fn_{i}'] for i in range(40)]
expected = [fn(12) for fn in fns]

t0 = time.monotonic()
paal.install(
    engine='hir',
    threshold=5,
    compile_workers=3,
    self_accel=False,
    vault=paal.VaultConfig(cache_dir=cache_dir, read_only=True, use_bundled=False),
)
try:
    # Keep the foreground thread 100% CPU-bound on the same single vCPU while 3 workers settle from Vault.
    deadline = t0 + 30.0
    settled_s = None
    last_comp = -1
    streak = 0
    while time.monotonic() < deadline:
        got = [fn(12) for fn in fns]
        assert got == expected
        # Read `_compiles` directly so the `JitRuntime.compiles` property getter does not become a hot 41st compile.
        c = prt._RUNTIME._compiles
        if c >= 40 and c == last_comp and prt._RUNTIME.is_idle():
            streak += 1
            if streak >= 5:
                settled_s = time.monotonic() - t0
                break
        else:
            streak = 0
        last_comp = c

    eng = prt._RUNTIME._engine
    out = {
        'settled_s': settled_s,
        'compiles': prt._RUNTIME._compiles,
        'idle': prt._RUNTIME.is_idle(),
        'cache': eng.stats.snapshot(),
        'workers_started': worker_starts[0],
        'scratch_alive': any(r.alive for r in prt._RUNTIME._runners),
    }
    print(json.dumps(out))
finally:
    paal.shutdown()
"""


def test_multiworker_vault_restart_does_not_cliff_on_1_vcpu() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    with tempfile.TemporaryDirectory(prefix='paal-1vcpu-') as tmp:
        src_path = os.path.join(tmp, 'v1vcpu_mod.py')
        cache_dir = os.path.join(tmp, 'vault')
        with open(src_path, 'w', encoding='utf-8') as f:
            f.write(_WORKLOAD_SRC)

        timeout_s = 360 if _SAN else 120
        r1 = subprocess.run(  # noqa: S603
            [sys.executable, '-W', 'ignore', '-c', _POPULATE_DRIVER, cache_dir, src_path],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        assert r1.returncode == 0, (r1.returncode, r1.stdout[-500:], r1.stderr[-1500:])

        r2 = subprocess.run(  # noqa: S603
            [sys.executable, '-W', 'ignore', '-c', _RESTART_1VCPU_DRIVER, cache_dir, src_path],
            capture_output=True,
            text=True,
            timeout=timeout_s,
            check=False,
        )
        assert r2.returncode == 0, (r2.returncode, r2.stdout[-500:], r2.stderr[-1500:])
        out = json.loads(r2.stdout.strip().splitlines()[-1])
        cache = out['cache']
        assert out['settled_s'] is not None, out
        assert out['idle'] is True, out
        assert cache['hits'] >= 35, out
        assert cache['load_failures'] == 0, out
        if cache['misses'] == 0:
            assert out['workers_started'] == 0, out
            assert out['scratch_alive'] is False, out
        # Before the fix, 40 hits on 1 vCPU with workers=3 took ~40+ s of `load_seconds`.
        max_load_s = 10.0 if _SAN else 3.0
        assert cache['load_seconds'] < max_load_s, out


def test_reloc_worker_argv_and_root_package_resolution() -> None:
    from .. import worker as vw  # noqa: PLC0415

    assert vw._parse_worker_argv([]) == (None, False, None)  # noqa: SLF001
    assert vw._parse_worker_argv(['cache_dir']) == ('cache_dir', False, None)  # noqa: SLF001
    assert vw._parse_worker_argv(['--use-bundled', '--bundled-dir', 'bundled_dir', 'cache_dir']) == (  # noqa: SLF001
        'cache_dir',
        True,
        'bundled_dir',
    )
    assert (vw.__package__ or vw.__name__).partition('.')[0] == 'paal'
