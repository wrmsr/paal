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
   front-end compiler on demand, routes Tier-1, optimizing compiles, and cold stubs through the worker subprocess,
   and keeps all non-lite `paal.qbe.*` / `paal.asm.*` (plus `paal.mir.render`) completely unloaded in the parent
   process (allowing only `paal.qbe` / `paal.qbe.lite.*` and `paal.asm` / `paal.asm.lite.*` /
   `paal.asm.arch.<arch>.lite.*`).
5. Warm ARM64 relocation patching (`patch_arm64_raw`) loads only `paal.asm.lite.*` and `paal.asm.arch.arm64.lite.*`.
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
from ..config import CacheConfig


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

expected_a = sum((i * 3) ^ 12 for i in range(12))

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
            assert ns['compute_a'](12) == expected_a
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
expected_a = sum((i * 3) ^ 12 for i in range(12))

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
            assert ns['compute_a'](12) == expected_a
            assert ns['compute_b'](box, 6) == 48
        deadline = time.monotonic() + 30.0
        while not prt._RUNTIME.is_idle() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert prt._RUNTIME.is_idle()
    eng = prt._RUNTIME._engine
    stats = eng.stats.snapshot()
    last_preload = eng.last_preload
    compiler_loaded = eng._compiler_loaded
    loaded_mods = tuple(sys.modules)
finally:
    paal.shutdown()

loaded_heavy = sorted(
    m for m in loaded_mods
    if any(m == p or m.startswith(p + '.') for p in heavy_prefixes)
    and m not in ('paal.asm', 'paal.asm.arch', 'paal.asm.arch.arm64', 'paal.asm.arch.amd64')
    and not m.startswith(('paal.asm.lite', 'paal.asm.arch.arm64.lite', 'paal.asm.arch.amd64.lite'))
)
print(json.dumps({
    'stats': stats,
    'last_preload': last_preload,
    'loaded_heavy': loaded_heavy,
    'compiler_loaded': compiler_loaded,
}))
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
expected_cold = 1 + sum(i * i for i in range(1, 11))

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
            assert ns['cold_new_fn'](10) == expected_cold
        deadline = time.monotonic() + 60.0
        while not prt._RUNTIME.is_idle() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert prt._RUNTIME.is_idle()
    eng = prt._RUNTIME._engine
    eng.flush(compact=False)
    stats = eng.stats.snapshot()
    compiler_loaded = eng._compiler_loaded
    loaded_mods = tuple(sys.modules)
finally:
    paal.shutdown()

backend_mods = sorted(
    m for m in loaded_mods
    if (
        m == 'paal.qbe' or m.startswith('paal.qbe.') or
        m == 'paal.asm' or m.startswith('paal.asm.') or
        m == 'paal.mir.render'
    )
)
print(json.dumps({
    'stats': stats,
    'compiler_loaded': compiler_loaded,
    'backend_mods': backend_mods,
}))
"""


_EMPTY_VAULT_COLD_MISS_DRIVER = r"""
import json, sys, time
import paal
from paal import runtime as prt

cache_dir = sys.argv[1]
src_path = sys.argv[2]
ns = {'__name__': 'lazy_vault_mod', '__file__': src_path}
with open(src_path, 'r', encoding='utf-8') as f:
    src = f.read()
exec(compile(src, src_path, 'exec'), ns)
expected_a = sum((i * 3) ^ 12 for i in range(12))
expected_cold = 1 + sum(i * i for i in range(1, 11))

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
    box = ns['Box'](7)
    for _ in range(4):
        for _ in range(30):
            assert ns['compute_a'](12) == expected_a
            assert ns['compute_b'](box, 6) == 48
            assert ns['cold_new_fn'](10) == expected_cold
        deadline = time.monotonic() + 60.0
        while not prt._RUNTIME.is_idle() and time.monotonic() < deadline:
            time.sleep(0.01)
    assert prt._RUNTIME.is_idle()
    eng = prt._RUNTIME._engine
    eng.flush(compact=False)
    stats = eng.stats.snapshot()
    compiler_loaded = eng._compiler_loaded
    loaded_mods = tuple(sys.modules)
finally:
    paal.shutdown()

backend_mods = sorted(
    m for m in loaded_mods
    if (
        m == 'paal.qbe' or m.startswith('paal.qbe.') or
        m == 'paal.asm' or m.startswith('paal.asm.') or
        m == 'paal.mir.render'
    )
)
print(json.dumps({
    'stats': stats,
    'compiler_loaded': compiler_loaded,
    'backend_mods': backend_mods,
}))
"""


_ARM64_PATCH_LITE_DRIVER = r"""
import json, struct, sys
from paal.hir.vault.artifact import Arm64RelocSpec
from paal.hir.vault.loader import patch_arm64_raw

# Exercise abs64, adr_page21, add_lo12, ldst64_lo12, and call26 patching.
buf = bytearray(24)
struct.pack_into('<I', buf, 0, 0x90000000)   # adrp x0, #0
struct.pack_into('<I', buf, 4, 0x91000000)   # add x0, x0, #0
struct.pack_into('<I', buf, 8, 0xf9400000)   # ldr x0, [x0, #0]
struct.pack_into('<I', buf, 12, 0x94000000)  # bl #0
relocs = (
    Arm64RelocSpec(0, 'adr_page21', 0),
    Arm64RelocSpec(4, 'add_lo12', 16),
    Arm64RelocSpec(8, 'ldst64_lo12', 24),
    Arm64RelocSpec(12, 'call26', 0),
    Arm64RelocSpec(16, 'abs64', 8),
)
patched = patch_arm64_raw(bytes(buf), base_addr=0x10000, pt_offset=0x2000, arm64_relocs=relocs)
assert struct.unpack_from('<Q', patched, 16)[0] == 0x12008
assert ((struct.unpack_from('<I', patched, 4)[0] >> 10) & 0xfff) == 16
assert ((struct.unpack_from('<I', patched, 8)[0] >> 10) & 0xfff) == 3

backend_mods = sorted(
    m for m in sys.modules
    if m == 'paal.qbe' or m.startswith('paal.qbe.') or m == 'paal.asm' or m.startswith('paal.asm.')
)
print(json.dumps({'backend_mods': backend_mods}))
"""


def _non_lite_backend_mods(mods: list[str]) -> list[str]:
    allowed_exact = {'paal.qbe', 'paal.asm', 'paal.asm.arch', 'paal.asm.arch.amd64', 'paal.asm.arch.arm64'}
    allowed_prefixes = (
        'paal.qbe.lite',
        'paal.asm.lite',
        'paal.asm.arch.amd64.lite',
        'paal.asm.arch.arm64.lite',
    )
    return [
        m for m in mods
        if m not in allowed_exact and not any(m == p or m.startswith(p + '.') for p in allowed_prefixes)
    ]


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
        assert mdata['stats']['uncacheable'] == 0, mdata
        assert mdata['stats']['load_failures'] == 0, mdata
        leaked = _non_lite_backend_mods(mdata['backend_mods'])
        assert leaked == [], f'non-lite backend modules loaded in parent on worker miss: {leaked}'


@pytest.mark.skipif(not native_backend(), reason='requires native backend')
@pytest.mark.skipif(_SAN, reason='slow subprocess test under sanitizers')
def test_empty_vault_cold_miss_with_worker_keeps_non_lite_backends_unloaded() -> None:
    """Even on a brand-new empty Vault (cold entry stubs + cold ll/pm stubs), worker mode loads no non-lite backend."""

    with tempfile.TemporaryDirectory(prefix='paal_lazy_empty_') as tmp:
        cache_dir = os.path.join(tmp, 'vault')
        src_path = os.path.join(tmp, 'lazy_vault_mod.py')
        with open(src_path, 'w', encoding='utf-8') as f:
            f.write(_WORKLOAD_SRC)

        proc = subprocess.run(
            [sys.executable, '-c', _EMPTY_VAULT_COLD_MISS_DRIVER, cache_dir, src_path],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert proc.returncode == 0, f'empty vault miss failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        assert data['compiler_loaded'] is True, data
        assert data['stats']['saved'] >= 2, data
        assert data['stats']['uncacheable'] == 0, data
        assert data['stats']['load_failures'] == 0, data
        leaked = _non_lite_backend_mods(data['backend_mods'])
        assert leaked == [], f'non-lite backend modules loaded in parent on cold empty Vault: {leaked}'


def test_arm64_patch_raw_only_imports_asm_lite() -> None:
    """
    `patch_arm64_raw` (warm ARM64 Vault load path) imports only `paal.asm.lite.*` and `paal.asm.arch.arm64.lite.*`.
    """

    proc = subprocess.run(
        [sys.executable, '-c', _ARM64_PATCH_LITE_DRIVER],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert proc.returncode == 0, f'arm64 patch lite failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}'
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    mods = data['backend_mods']
    assert 'paal.asm.arch.arm64.lite.linking' in mods, mods
    assert 'paal.asm.arch.arm64.lite.fields' in mods, mods
    leaked = _non_lite_backend_mods(mods)
    assert leaked == [], f'non-lite asm/qbe modules loaded by patch_arm64_raw: {leaked}'
    assert not any(m == 'paal.qbe' or m.startswith('paal.qbe.') for m in mods), mods
