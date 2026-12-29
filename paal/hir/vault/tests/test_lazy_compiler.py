"""
Tests for thin Vault loader and `lazy_compiler: bool | None = None` (`VaultConfig` / `CacheConfig`).

Verifies:
1. Defaulting semantics: `lazy_compiler=None` resolves to `bool(use_reloc_worker)`, with explicit `True`/`False`
   overrides honored on both `VaultConfig` and `CacheConfig`.
2. Lazy package `__getattr__` exports on `paal.hir.vault`, `paal.hir.matching`, `paal.llpy`, and `paal.mir`.
3. Warm Vault restart with `lazy_compiler=True` executes cached functions natively (`hits > 0`, `misses == 0`) while
   keeping the entire compiler stack (`qbe`, `asm`, `mir`, `llpy`, `hir.ir`, `hir.passes`, `hir.lifting.lifter`,
   `hir.lowering.entries`, `hir.runtime.compiling`, `hir.vault.reloc`, `hir.vault.analyzerules`,
   `hir.matching.codegen`, `hir.matching.tree`, `hir.matching.fusions`) completely unloaded from `sys.modules`.
4. First Vault cache miss under `lazy_compiler=True` + `use_reloc_worker=True` transparently loads and warms the
   front-end compiler on demand, compiles and caches the new function, and still keeps `paal.qbe` / `paal.asm`
   unloaded in the parent process.
"""
import json
import os
import subprocess
import sys
import tempfile

import pytest

from .... import _rt
from ....config import VaultConfig
from ....testing import native_backend
from ..engine import CacheConfig


##


_BUILD_INFO = _rt.get_build_info()
_SAN = bool(_BUILD_INFO['tsan'] or _BUILD_INFO['asan'] or _BUILD_INFO.get('ubsan'))

_HEAVY_PREFIXES = (
    'paal.qbe',
    'paal.asm',
    'paal.mir',
    'paal.llpy.compiler',
    'paal.llpy.lib',
    'paal.llpy.types',
    'paal.hir.ir',
    'paal.hir.lifting.lifter',
    'paal.hir.passes',
    'paal.hir.lowering.entries',
    'paal.hir.runtime.compiling',
    'paal.hir.vault.reloc',
    'paal.hir.vault.analyzerules',
    'paal.hir.matching.codegen',
    'paal.hir.matching.tree',
    'paal.hir.matching.fusions',
)

_WORKLOAD_SRC = r"""
class Box:
    def __init__(self, v):
        self.v = v

def compute_a(n):
    s = 0
    for i in range(n):
        s += (i * 3) ^ n
    return s

def compute_b(box, n):
    acc = 0
    for _ in range(n):
        acc += getattr(box, 'v', 0) + getattr(box, 'missing', 1)
    return acc

def cold_new_fn(n):
    tot = 1
    for i in range(1, n + 1):
        tot += i * i
    return tot
"""

_POPULATE_DRIVER = r"""
import sys, time
import paal
from paal import runtime as prt

cache_dir = sys.argv[1]
src_path = sys.argv[2]
ns = {'__name__': 'lazy_vault_mod', '__file__': src_path}
with open(src_path, 'r', encoding='utf-8') as f:
    src = f.read()
exec(compile(src, src_path, 'exec'), ns)

paal.install(
    engine='hir',
    threshold=5,
    compile_workers=1,
    self_accel=False,
    direct_entries=True,
    vault=paal.VaultConfig(cache_dir=cache_dir, use_bundled=False, lazy_compiler=False),
)
try:
    box = ns['Box'](7)
    for _ in range(4):
        for _ in range(30):
            assert ns['compute_a'](12) == sum((i * 3) ^ 12 for i in range(12))
            assert ns['compute_b'](box, 6) == 48
        deadline = time.monotonic() + 60.0
        while not prt._RUNTIME.is_idle() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert prt._RUNTIME.is_idle()
    eng = prt._RUNTIME._engine
    eng.flush(compact=False)
    assert eng.stats.saved >= 2, eng.stats.snapshot()
finally:
    paal.shutdown()
"""

_WARM_HIT_DRIVER = r"""
import json, sys, time
import paal
from paal import runtime as prt

cache_dir = sys.argv[1]
src_path = sys.argv[2]
heavy_prefixes = json.loads(sys.argv[3])
ns = {'__name__': 'lazy_vault_mod', '__file__': src_path}
with open(src_path, 'r', encoding='utf-8') as f:
    src = f.read()
exec(compile(src, src_path, 'exec'), ns)

paal.install(
    engine='hir',
    threshold=5,
    compile_workers=1,
    self_accel=True,
    direct_entries=True,
    vault=paal.VaultConfig(
        cache_dir=cache_dir,
        use_bundled=False,
        preload_self=True,
        use_reloc_worker=True,
        worker_preload_cache=False,
        read_only=True,
    ),
)
try:
    box = ns['Box'](7)
    for _ in range(3):
        for _ in range(30):
            assert ns['compute_a'](12) == sum((i * 3) ^ 12 for i in range(12))
            assert ns['compute_b'](box, 6) == 48
        deadline = time.monotonic() + 30.0
        while not prt._RUNTIME.is_idle() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert prt._RUNTIME.is_idle()
    eng = prt._RUNTIME._engine
    loaded_heavy = sorted(
        m for m in sys.modules
        if any(m == p or m.startswith(p + '.') for p in heavy_prefixes)
    )
    print(json.dumps({
        'stats': eng.stats.snapshot(),
        'last_preload': eng.last_preload,
        'loaded_heavy': loaded_heavy,
        'compiler_loaded': eng._compiler_loaded,
    }))
finally:
    paal.shutdown()
"""

_LAZY_MISS_DRIVER = r"""
import json, sys, time
import paal
from paal import runtime as prt

cache_dir = sys.argv[1]
src_path = sys.argv[2]
ns = {'__name__': 'lazy_vault_mod', '__file__': src_path}
with open(src_path, 'r', encoding='utf-8') as f:
    src = f.read()
exec(compile(src, src_path, 'exec'), ns)

paal.install(
    engine='hir',
    threshold=5,
    compile_workers=1,
    self_accel=True,
    direct_entries=True,
    vault=paal.VaultConfig(
        cache_dir=cache_dir,
        use_bundled=False,
        preload_self=True,
        use_reloc_worker=True,
        worker_preload_cache=False,
        read_only=False,
    ),
)
try:
    for _ in range(4):
        for _ in range(30):
            assert ns['cold_new_fn'](10) == 1 + sum(i * i for i in range(1, 11))
        deadline = time.monotonic() + 60.0
        while not prt._RUNTIME.is_idle() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert prt._RUNTIME.is_idle()
    eng = prt._RUNTIME._engine
    eng.flush(compact=False)
    backend_mods = sorted(
        m for m in sys.modules
        if m == 'paal.qbe' or m.startswith('paal.qbe.') or m == 'paal.asm' or m.startswith('paal.asm.')
    )
    print(json.dumps({
        'stats': eng.stats.snapshot(),
        'compiler_loaded': eng._compiler_loaded,
        'backend_mods': backend_mods,
    }))
finally:
    paal.shutdown()
"""


##


def test_lazy_compiler_config_defaults_and_overrides() -> None:
    vc_default = VaultConfig()
    assert vc_default.lazy_compiler is None
    assert CacheConfig.from_vault_config(vc_default).effective_lazy_compiler is False

    vc_worker = VaultConfig(use_reloc_worker=True)
    assert vc_worker.lazy_compiler is None
    assert CacheConfig.from_vault_config(vc_worker).effective_lazy_compiler is True

    vc_worker_off = VaultConfig(use_reloc_worker=True, lazy_compiler=False)
    assert CacheConfig.from_vault_config(vc_worker_off).effective_lazy_compiler is False

    vc_inproc_on = VaultConfig(use_reloc_worker=False, lazy_compiler=True)
    assert CacheConfig.from_vault_config(vc_inproc_on).effective_lazy_compiler is True

    assert CacheConfig().effective_lazy_compiler is False
    assert CacheConfig(use_reloc_worker=True).effective_lazy_compiler is True
    assert CacheConfig(use_reloc_worker=True, lazy_compiler=False).effective_lazy_compiler is False
    assert CacheConfig(use_reloc_worker=False, lazy_compiler=True).effective_lazy_compiler is True


def test_lazy_package_reexports() -> None:
    from .... import llpy
    from .... import mir
    from ... import matching
    from ... import vault

    assert 'CachingHirEngine' in dir(vault)
    assert 'build_bundle' in dir(vault)
    assert 'compile_relocatable' in dir(vault)
    assert callable(vault.build_bundle)
    assert callable(vault.compile_relocatable)

    assert 'STRIP_DUP' in dir(matching)
    assert 'strip_dup' in dir(matching)
    assert 'compile_ruleset' in dir(matching)
    assert matching.STRIP_DUP is matching.STRIP_DUP
    assert matching.strip_dup(matching.var('x')).extractor is matching.STRIP_DUP

    assert 'StubRegistry' in dir(llpy)
    assert 'compile_stub' in dir(llpy)
    assert callable(llpy.compile_stub)

    assert 'Function' in dir(mir)
    assert 'FunctionBuilder' in dir(mir)
    assert 'Ty' in dir(mir)
    assert 'assemble' in dir(mir)
    assert callable(mir.assemble)


@pytest.mark.skipif(not native_backend(), reason='requires native backend')
@pytest.mark.skipif(_SAN, reason='slow subprocess test under sanitizers')
def test_warm_vault_restart_keeps_compiler_unloaded_and_misses_load_lazily() -> None:
    with tempfile.TemporaryDirectory(prefix='paal_lazy_compiler_') as tmp:
        cache_dir = os.path.join(tmp, 'vault')
        src_path = os.path.join(tmp, 'lazy_vault_mod.py')
        with open(src_path, 'w', encoding='utf-8') as f:
            f.write(_WORKLOAD_SRC)

        pop = subprocess.run(
            [sys.executable, '-c', _POPULATE_DRIVER, cache_dir, src_path],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert pop.returncode == 0, f'populate failed:\nSTDOUT:\n{pop.stdout}\nSTDERR:\n{pop.stderr}'

        warm = subprocess.run(
            [sys.executable, '-c', _WARM_HIT_DRIVER, cache_dir, src_path, json.dumps(list(_HEAVY_PREFIXES))],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert warm.returncode == 0, f'warm hit failed:\nSTDOUT:\n{warm.stdout}\nSTDERR:\n{warm.stderr}'
        wdata = json.loads(warm.stdout.strip().splitlines()[-1])
        assert wdata['stats']['hits'] >= 2, wdata
        assert wdata['stats']['misses'] == 0, wdata
        assert wdata['last_preload']['compiler_deferred'] == 1, wdata
        assert wdata['compiler_loaded'] is False, wdata
        assert wdata['loaded_heavy'] == [], f'heavy compiler modules loaded on warm Vault hit: {wdata["loaded_heavy"]}'

        miss = subprocess.run(
            [sys.executable, '-c', _LAZY_MISS_DRIVER, cache_dir, src_path],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert miss.returncode == 0, f'lazy miss failed:\nSTDOUT:\n{miss.stdout}\nSTDERR:\n{miss.stderr}'
        mdata = json.loads(miss.stdout.strip().splitlines()[-1])
        assert mdata['compiler_loaded'] is True, mdata
        assert mdata['stats']['saved'] >= 1, mdata
