# 135 - Portable Wheel-Bundled Vault, First-Class `cpu_caps`, 3-Layer Storage, and Programmatic Hot-Set Bundling

> **Status:** Implemented and verified (`CACHE_FORMAT_VERSION = 11`, `make check` 0 errors across 1,284 files,
> `5,263 passed / 0 failed` full pytest suite, `_rt` helper count unchanged at `30`, real `.whl` build + `stampdist` +
> `--into-wheel` + fresh-venv install E2E verified with shifted `_rt.so` `mtime`).
> Builds on [docs/126](126-hir-vault-lsm-pycache.md) (LSM packfiles & `__pycache__/__paal__`) and
> [docs/133](133-hir-capability-decomposition-and-vault-configs.md) (Vault config records).

---

## 1. Motivation & Design Goals

Enabling `self_accel=True` without a warm disk cache speeds up steady-state compilation by ~1.65-2.4x, but cold
processes pay the upfront cost of compiling `paal`'s own compiler before user code settles. Meanwhile, precompiling
the *entire* compiler (~2,400+ reachable functions) takes ~30 CPU-minutes and >100 MiB of executable RAM — untenable
to ask users to warm per virtualenv or ship wholesale.

Profiling `compile_code(..., tier=OPTIMIZING)` revealed a steep Pareto curve:

- Out of ~19,600 code objects in `paal/{hir,qbe,asm,mir,cpy,utils}`, only ~2,400 execute on a given arch.
- The top **~280-300 functions** account for **~88% of compiler Python self-time**, fit in **~7.2 MiB uncompressed
  `.text` (~4.4 MiB zstd)**, and add only **~34 MiB steady RSS**.
- 11 of the top 20 hottest compiler functions exceed `4096 B` of bytecode (`_Spill.spill`, `rematerialize`,
  `_Rega.rega`, `_Rega._doblk`, `fill_alias`, `_Amd64SysvAsmEmitfn`, etc., all `< 12 KB`), so bundling must lift the
  `4096 B` live-self-accel cap.

This work delivers:

1. **First-class `cpu_caps` bitmasks** with portable wheel baselines (`lse=False` / ARMv8.0-A on `linux/arm64`,
   `lse=True` on `darwin/arm64`, `0` / x86-64-v1 on `amd64`) while allowing future host-CPU-specialized compiles to
   coexist and transparently shadow bundled baseline code without mutating the wheel.
2. **Portable, inspectable cryptographic epochs** and **relocatable `bool_ref`** (eliminating the `bool_delta`
   build-constant carve-out) without degrading zero-friction dev checkouts.
3. **3-layer Vault storage**: Layer 1 read-only wheel-bundled packs + Layer 2 per-venv `__pycache__/__paal__` +
   Layer 3 opt-in (off-by-default) shared user/system cache.
4. **Programmatic compiler hot-set discovery & wheel bundling** (`paal/hir/vault/bundle.py` + `python -m paal.hir.vault
   bundle`), wired into `pyproject.toml`, `Makefile`, and `docker/wheel/Dockerfile`.

All architecture-specific logic remains strictly below HIR (in `paal/targets.py`, QBE target selection, and Vault
pack/relocation metadata).

---

## 2. First-Class CPU Capabilities (`cpu_caps`)

### 2.1 Capability Model (`paal/targets.py`)

`Target` gains an optional `cpu_caps: int | None = None` field and an `effective_cpu_caps` property (falling back to
`host_cpu_caps(self.arch, self.platform)` when `None`). Capability bits are 64-bit unsigned, architecture-scoped
bitmasks:

- `CPU_CAP_BASELINE = 0`
- `CPU_CAP_ARM64_LSE = 1 << 0` (ARMv8.1 LSE atomics such as `casalb`; extensible for future ARM64 or AMD64 bits)

Key helpers in `paal/targets.py`:

| Helper | Behavior |
|---|---|
| `baseline_cpu_caps(arch, platform)` | Portable wheel floor: `0` (`lse=False`, ARMv8.0-A — runs on RPi 3/4, Graviton1, etc.) on `linux/arm64`; `CPU_CAP_ARM64_LSE` (`lse=True`) on `darwin/arm64` (all Apple Silicon M1-M4); `0` (x86-64-v1) on `amd64`. |
| `host_cpu_caps(arch, platform)` | Host-supported bits (`darwin/arm64 -> LSE`, native `linux/arm64` probes `/proc/cpuinfo` `Features` for `atomics` cached via `@functools.cache`, else `0`). |
| `caps_compatible(required, available)` | `(required & available) == required`. |
| `format_cpu_caps(arch, caps)` / `parse_cpu_caps(arch, spec)` | Lossless human-readable formatting/parsing (`'baseline'`, `'host'`, `'lse'`, `'lse+...'`, hex, int). |

`paal/qbe/arm64/targ.py:_host_arm64_lse()` now delegates directly to `host_cpu_caps('arm64', sys.platform)` so there is
a single source of truth.

### 2.2 Architecture-Oblivious Threading

`cpu_caps` flows as an opaque `int | None` from `Target` into QBE target construction only:

- `paal/mir/backend.py`: `_qbe_target(arch, *, cpu_caps=None)` maps `arm64` + `cpu_caps` to
  `t_arm64(lse=bool(cpu_caps & CPU_CAP_ARM64_LSE))`. Threaded through `_context`, `_qbe_to_asm`, `_qbe_to_module`,
  `function_to_code`, `records_to_code`, `assemble`, etc.
- `paal/hir/runtime/compiling.py` & `paal/hir/lowering/entries.py`: Forward `cpu_caps=tgt.cpu_caps` to `assemble(...)`
  with zero arch conditionals.
- `paal/hir/vault/{mirrewrite,worker,reloc,stubs_cache}.py`: Thread `cpu_caps=tgt.effective_cpu_caps` into
  `_assemble_relocatable`, `RelocWorkerClient`, `build_relocatable_stubs`, and `_build_ll_stub_part`.
- In `paal/hir/vault/reloc.py`, `eff_use_deps` was updated from `target is None` to `is_native`
  (`target is None or target.arch == get_native_target().arch`), so compiling natively with an explicit lower
  `cpu_caps` (e.g., `lse=False` on an LSE-capable Linux ARM64 build host) preserves full `DepSet` watches.

### 2.3 Binary Format v11 & Compatibility / Shadowing Rules

`CACHE_FORMAT_VERSION` bumped from `10` to `11`:

- **`VariantSpec` (`paal/hir/vault/keys.py`):** Added `cpu_caps: int = 0` (included in `tag()` and `variant_subkey()`
  so baseline and specialized variants never collide).
- **`.pvpack` (`paal/hir/vault/pack.py`):**
  - Header struct (`<8sHHBBHQQI`, 36 B) stores 64-bit `cpu_caps` = **bitwise AND** of all entries' `cpu_caps`.
    - For single-tier packs (bundled baseline or single-host packs), `header.cpu_caps` equals that exact mask — so an
      older CPU skips an entire incompatible LSE pack in O(1) without scanning entries.
    - For mixed-caps packs (e.g., after compacting a shared cache written by both ARMv8.0 and ARMv8.1 hosts),
      `header.cpu_caps` is `0` (`0 & LSE == 0`), keeping baseline entries reachable while per-entry `cpu_caps` filters
      out unsupported entries before payload decompression.
  - Entry struct (`<BBHHHIIQQQQIII`) stores per-entry 64-bit `cpu_caps`.
  - Added `PACK_FLAG_BUNDLED = 1 << 1` so tools and `info` identify bundled wheel packs cleanly.
- **Stubs (`paal/hir/vault/stubs_cache.py`, `store.py`):**
  - `CachedStubBundle` and `LL_STUB` JSON headers store `cpu_caps`.
  - `PackStore` keys `ENTRY_STUBS` by `(code_extra_index, cpu_caps)` (16 B subkey) and `LL_STUB` by `cpu_caps` (8 B
    subkey) so baseline and specialized stubs coexist across compaction.
- **Compaction (`paal/hir/vault/compact.py`):** Preserves `meta.cpu_caps` verbatim and enforces `max_variants` per
  `(code_digest, cpu_caps)` so different CPU tiers never crowd each other out.
- **Selection & fail-closed validation (`store.py`, `routing.py`, `engine.py`, `loader.py`, `stubs_cache.py`):**
  - Incompatible entries are skipped at pack-header, entry-metadata, and materialize layers (fail-closed `LoadError`).
  - Among compatible entries across all layers, selection ranks by:
    1. **Highest matching `cpu_caps`** (`(-caps.bit_count(), -caps)`),
    2. Non-`held_back` before `held_back`,
    3. Layer precedence (**Layer 2 > Layer 3 > Layer 1**), then newest pack (`L0` before `L1`).

---

## 3. Relocatable `bool_ref` & Portable Human-Readable `epoch`

### 3.1 Eliminating `bool_delta` (`mirstate.py`, `mirrewrite.py`, `epoch.py`)

Previously, `MirState.bool_ref` baked the build-constant address difference `_PY_TRUE_ADDR - _PY_FALSE_ADDR` as a raw
immediate, requiring an audit carve-out in `_audit_surviving_constants` and a `bool_delta` input in `epoch.py`.

Now, when `self._relocating` is `True` ([mirstate.py](file:///work/git/paal/hir/lowering/mirstate.py#L626-L637)):

```python
t_true = b.copy(_PY_TRUE_ADDR | _OBJ.stackref_tag_refcnt)
t_false = b.copy(_PY_FALSE_ADDR | _OBJ.stackref_tag_refcnt)
delta = b.sub(t_true, t_false)
return b.add(t_false, b.mul(norm, delta))
```

Both `t_true` and `t_false` relocate through `$__pt` as regular tagged `RuntimeAddrSlot`s (and save the trailing
`b.or_(addr, tag)` instruction because both addresses are 8-byte aligned so the tag cancels in `t_true - t_false`).
The `bool_delta` carve-out in `mirrewrite.py` and `epoch.py` has been removed completely.

### 3.2 Human-Readable Portable Epoch Manifest (`epoch.py`)

`epoch` is now literally the 16-hex SHA-256 prefix of a canonical, human-readable, line-oriented UTF-8 manifest
returned by `format_epoch_manifest(inputs)` / `epoch_manifest(...)` (inspectable via
`python -m paal.hir.vault info --epoch-manifest`):

```text
format=hir-codecache-v11
_rt=<sha256-of-_rt.so-bytes-when-stamped | size:mtime_ns-in-dev>
entry_layout=<sha256>
float_layout=<sha256>
ll_layout=<sha256>
long_layout=<sha256>
object_layout=<sha256>
python=py=3.15.3-final abi=t endian=little gil=0 os=linux arch=x86_64
revision=<git-sha-when-stamped>
type_layout=<sha256>
```

Portability & dev-ergonomics changes:

- **`python`:** Drops `sys.version`'s build-date/compiler banner so manylinux, Python Build Standalone (`uv`), Debian,
  Ubuntu, Homebrew, and conda builds of the same CPython `3.15.3t` ABI share bundled packs whenever their 6 structural
  C layout hashes (`object_layout`, `entry_layout`, `type_layout`, `long_layout`, `float_layout`, `ll_layout`) match.
- **`_rt`:**
  - **Stamped wheel builds (`mode='fast'` and `__revision__` set):** Hashes `_rt.so` bytes with SHA-256 (~0.5 ms),
    making wheel bundles 100% immune to pip/wheel-unzip `mtime_ns` while still invalidating on any `_rt.so` rebuild.
  - **Unstamped dev checkouts (`mode='fast'` and `__revision__ is None`):** Retains fast `(st_size, st_mtime_ns)` on
    `_rt.so` and `paal/*.py` so local C++ or Python edits auto-invalidate with zero friction.

---

## 4. 3-Layer Vault Storage & Boot Preload Optimization

### 4.1 Layers & Precedence (`paal/hir/vault/routing.py`, `paal/config.py`)

| Layer | Location | Config Knob | Default | Mutability | Role |
|---|---|---|---|---|---|
| **Layer 1 (Bundled)** | `paal/hir/vault/bundled/11/` | `use_bundled` (`bundled_dir` override) | **ON** (`True`) | Strictly read-only | Wheel-shipped portable baseline hot compiler + vault + stubs pack. Never written or compacted; skips source `mtime_ns`/path checks. |
| **Layer 2 (Local / Venv)** | `<root_pkg>/__pycache__/__paal__/11/` (or `cache_dir`) | `cache_dir` | Per-package `__pycache__` | Read-write (`.pyc` degrade) | All user/venv packages, non-bundled compiler functions, and local host-CPU-specialized overrides shadowing Layer 1. |
| **Layer 3 (Shared)** | User/system dir (`default_shared_cache_dir()` helper) | `shared_cache_dir`, `shared_cache_read_only` | **OFF** (`None`) | Opt-in R/W or R/O | Optional tested shared cache across multiple virtualenvs (`fallback_dir` preserved for read-only site-packages fallback). |

Read / write routing behavior:

- **Default (`shared_cache_dir=None`, `cache_dir=None`):** Reads `[Layer 2 (__pycache__), Layer 1 (bundled)]`; writes to
  Layer 2 `__pycache__` (falling back to `fallback_dir` if read-only).
- **Opt-in writable shared cache (`shared_cache_dir=S`):** Reads `[Layer 2, Layer 3 (S), Layer 1]`; writes to Layer 3
  (`S`) so multiple venvs share newly compiled code seamlessly.
- **Opt-in read-only shared cache (`shared_cache_dir=S, shared_cache_read_only=True`):** Reads
  `[Layer 2, Layer 3 (S), Layer 1]`; writes to Layer 2 `__pycache__`.
- **Explicit `cache_dir=C`:** Reads `[Layer 2 (C), Layer 3 (if set), Layer 1 (if use_bundled)]`; writes to `C`.
- **Stubs (`ENTRY_STUBS` & `LL_STUB`):** `stubs_cache.py` now queries `VaultRouter` across all readable layers (Layer
  2 -> Layer 3 -> Layer 1, ranking highest compatible `cpu_caps`) and writes exclusively to `stubs_write_store()` (never
  Layer 1).

### 4.2 Boot Preload Optimization (`paal/hir/vault/store.py`, `engine.py`)

- `CachingHirEngine.preload_on_install()` with `preload_self=True` now walks the extended compiler package prefixes
  (`hir`, `llpy`, `bytecode`, `opinfo`, `sites`, `utils.collections.ints`, `utils.dataclasses` in addition to
  `self_module_prefixes`) so bundled hot functions outside `DEFAULT_SELF_PACKAGES` (like `paal.hir` passes) preload
  automatically at boot.
- Profiling cold preload across 10,930 `paal.*` code objects showed ~620 ms spent computing SHA-256 `code_digest`
  and calling `read_stores_for_code` (`os.stat`) on the ~10,650 unbundled functions. Two optimizations eliminated this:
  1. `PackStore.list_code_keys_and_qualnames()` returns `(hex_keys, qualnames_or_none)` from the in-memory pack index;
     `preload_modules()` skips `code_digest(code)` whenever `code.co_qualname not in qset` (falling back conservatively
     when any entry has an empty `qualname`), cutting `code_digest` calls by ~60x.
  2. `preload_modules()` memoizes `read_stores_for_code` by root package name (`mname.partition('.')[0]`), cutting
     `posix.stat` calls from ~14,200 down to ~5.
- Result: Cold `install(preload_self=True)` for 280 bundled functions dropped from `1202 ms -> 750 ms` (`w1`) and
  `848 ms -> 630 ms` (`w4`).

---

## 5. Programmatic Hot-Set Discovery & Wheel Bundling (`paal/hir/vault/bundle.py`)

### 5.1 Three-Phase Pipeline

1. **Programmatic Hot-Set Discovery (`discover_hot_set`):**
   - Compiles a deterministic, zero-external-dependency training corpus (`json.{decoder,encoder}`, `difflib`,
     `argparse`, `ipaddress`, `csv`, `re._parser`, `tomllib._parser`, `urllib.parse`, `textwrap`, plus `paal` compiler
     modules `qbe.{gvn,live}`, `hir.passes.folding`, `mir.peephole`) through `compile_code(..., tier=OPTIMIZING)` under
     `cProfile` (`allow_instrumented=True`).
   - Maps profile hits back to live `(CodeType, dicts)` across `DEFAULT_BUNDLE_PACKAGES` (excluding tests/bench/cli/viz
     and `hir.vault`), ranks descending by self-time, and greedily selects up to `target_share=0.88`,
     `max_functions=400`, and `max_bytecode=12288` (capturing the hot `4-10 KB` QBE/MIR pass drivers).
   - Separately profiles a short relocatable save + reload cycle to discover the hot `paal.hir.vault` bootstrap
     functions (`max_vault_functions=80`, 90% of vault self-time) when `include_vault=True`.

2. **Targeted Profiled Compilation & Pre-Settle (`build_bundle`):**
   - Targets `baseline_cpu_caps(native.arch, native.platform)` by default (`--cpu-caps` overridable).
   - Installs `paal` with `threshold=10**9` and `self_threshold=10**9` so **only** the discovered hot set compiles (zero
     wasted cold compiles or unused `llpy` stubs).
   - **Wave A (Profiling):** Compiles only the discovered hot set to fast Tier-1 profiling code in parallel, then drives
     a built-in feature showcase (slotted/dict classes, `@dataclass` records, polymorphic methods, floats/`math.sqrt`,
     wide 64-bit ints + `struct`, containers/strings, generators + `yield from`, closures + `nonlocal`,
     `try/except/finally`) plus a corpus slice through **both** `FIRST` (`fast=True`) and real profiled `OPTIMIZING`
     compiles (plus relocatable save/load for vault functions). This ensures bundled compiler functions observe real
     speculative IR (`ColdCall`, `DeoptTable`, `RecordCtor`, `FloatBinary`, `CasB`, `fast=True`, etc.) before Tier-2.
   - **Wave B (Parallel Self-Accelerated Relocatable Compile):** Compiles Batch 1 (`bytecode_bytes <= 2048`) across
     free-threaded workers (`workers=0 -> min(16, cpu_count)`), saves and attaches them via `try_load_code`, then
     compiles Batch 2 (`bytecode_bytes > 2048`) in parallel at self-accelerated native speed. Only `llpy` stubs actually
     referenced by the bundled artifacts (plus `ENTRY_STUBS`) are compiled and persisted.
   - **Pre-Settle Pass (`_presettle_deopted_entries`):** Re-exercises the newly attached bundled compiler against the
     showcase and corpus slice, collects any bundled functions that recorded `deopts > 0`, and recompiles them once
     with their deopted bytecode offsets despecialized before pack emission.

3. **Budgeted Single-`L1` Pack Emission & Atomic Wheel Injection:**
   - Filters staged entries strictly to the discovered hot set (vault bootstrap entries first, then compiler entries in
     descending self-time order) + all `ENTRY_STUBS` and `LL_STUB`s, enforcing `max_code_bytes` (default `10 MiB`
     uncompressed `.text`).
   - Strips `source_relpath`, `source_mtime_ns`, `source_size` to `('', 0, 0)` and writes one compacted `L1` zstd
     `.pvpack` (`PACK_FLAG_BUNDLED`) + `bundle-manifest.json`.
   - `inject_bundle_into_wheel(wheel_path, bundle_dir)` inserts the `.pvpack` (`ZIP_STORED` to avoid double-deflate and
     keep wheel extraction instant) + manifest into `<pkg>/hir/vault/bundled/11/`, updates `.dist-info/RECORD` with
     exact SHA-256 hashes and sizes, and atomically replaces the wheel without modifying `_rt.so`.

### 5.2 Packaging & CLI Integration

- **`pyproject.toml`:** Added `'hir/vault/bundled/**/*.pvpack'` and `'hir/vault/bundled/**/*.json'` to
  `[tool.setuptools.package-data] 'paal'`; `.gitignore` ignores `paal/hir/vault/bundled/`.
- **`Makefile`:**
  - `make bundle-vault`: Builds a local portable baseline bundle into `paal/hir/vault/bundled/11/`.
  - `make package` (`BUNDLE_VAULT?=1`): Builds the native wheel, stamps `__revision__` via `stampdist`, installs into a
    temp venv, and runs `python -m paal.hir.vault bundle --into-wheel <whl>`.
  - `make _docker-build-wheel`: Passes `PAAL_REVISION` and `BUNDLE_VAULT` build args into `docker/wheel/Dockerfile`.
- **`docker/wheel/Dockerfile`:** After `auditwheel repair`, stamps `__revision__`, installs the repaired wheel in
  `/tmp`, runs `python -m paal.hir.vault bundle --into-wheel` when `BUNDLE_VAULT=1`, and in the `test` stage
  (`debian:trixie-slim` + Python Build Standalone `3.15.3t` via `uv`) smoke-tests
  `paal.install(self_accel=True, vault=VaultConfig(preload_self=True, read_only=True))` verifying `loaded > 0` and
  `stubs_from_cache == 1` across distros.
- **CLIs:**
  - `python -m paal`: Added `--vault-shared-dir` and `--vault-bundled` / `--no-vault-bundled` (`paal/cli.py`).
  - `python -m paal.hir.vault`: Added `bundle` subcommand (`--out-dir`, `--into-wheel`, `--discover-only`,
    `--target-share`, `--max-functions`, `--max-code-mb`, `--max-bytecode`, `--entry-modes`, `--cpu-caps`,
    `--revision`, `--no-vault`, `--corpus-max-functions`, `--workers`) and enhanced `info` with `--bundled`,
    `--epoch-manifest`, and `cpu_caps` / `bundled` reporting.

---

## 6. Verification & Benchmarks

### 6.1 Test Coverage

- New test suite [paal/hir/vault/tests/test_portable_bundle.py](file:///work/git/paal/hir/vault/tests/test_portable_bundle.py)
  covers:
  1. Relocated `bool_ref` on both `amd64` and `arm64`, absence of `bool_delta` in `epoch_inputs()`, and rejection of raw
     `id(True) - id(False)` by `_audit_surviving_constants`.
  2. Human-readable `epoch_manifest()`, invariance to `sys.version` banner, invariance of stamped epochs to `_rt.so`
     `mtime_ns` while unstamped dev epochs still invalidate.
  3. ARM64 `CasB` codegen (`cpu_caps=0` emits LL/SC `ldaxrb`/`stlxr` with no `casalb`; `cpu_caps=LSE` emits `casalb`),
     fail-closed `LoadError` when loading LSE artifacts/stubs on an ARMv8.0 target, pack-header O(1) skip, higher-caps
     ranking, and lossless mixed-caps `L1` compaction.
  4. Full 3-layer precedence & shadowing (Layer 2 > Layer 3 > Layer 1, higher `cpu_caps` overriding lower `cpu_caps`,
     Layer 1 never written/compacted, cross-venv opt-in `shared_cache_dir` hits, `shared_cache_read_only` fallback).
  5. End-to-end programmatic `discover_hot_set` -> `build_bundle` -> cold subprocess preload (`loaded`,
     `stubs_from_cache == 1`, `vault_bootstrapped`) -> `inject_bundle_into_wheel` (`ZIP_STORED`, `RECORD` SHA-256
     verification, untouched `_rt.so`) -> CLI `info --epoch-manifest`.
- Full repo verification:
  - `make gen && make check` (`flake8`, `ruff`, `mypy` across 1,284 files): **0 issues**.
  - `pytest -n auto paal`: **5,263 passed, 0 failed** (`213 skipped, 8 xfailed, 214 subtests passed`).
  - Real wheel E2E (`python -m build --wheel` -> `stampdist` -> `bundle --into-wheel` -> install in a fresh venv
    outside `/work/git` -> shift installed `_rt.so` `mtime` +24h): **57/57** bundled preload hits (`skipped=0`,
    `stubs_from_cache=1`, `vault_bootstrapped=31`, `errors=0`).

### 6.2 Production Bundle Telemetry & Cold-Start Speedup (`amd64/linux`, 48-vcore host, CPython `3.15.3t`)

Full default-config bundle (`--workers 16`, `target_share=0.88`, `max_code_mb=10`, `max_bytecode=12288`):

| Metric | Value |
|---|---|
| Build wall time (discover + Wave A + Wave B + pre-settle + pack) | `114.2 s` |
| Discovered hot set | `280` compiler + `28` vault functions (`88.05%` compiler self-time) |
| Bundled entries | `290` artifacts + `1` entry stub bundle + `239` `ll_stubs` |
| Uncompressed native `.text` | `7.20 MiB` (`7,548,864 B`) |
| Shipped zstd `.pvpack` size | `4.44 MiB` (`4,656,350 B`) |
| Steady process RSS delta (`bundled_w1` vs `baseline`) | `+33.7 MiB` (`109.1 -> 142.8 MiB`) |

**Cold-start 60-function stdlib `compile_code(..., tier=OPTIMIZING)` benchmark (median of 3 cold processes):**

| Mode | `install` + preload | 60-fn compile | Total cold time | Speedup (compile / total) | RSS end |
|---|---:|---:|---:|---:|---:|
| `baseline` (`self_accel=False`) | `1.3 ms` | `16.715 s` | `16.717 s` | `1.00x / 1.00x` | `109.1 MiB` |
| `self_cold` (`self_accel=True`, no vault) | `1.3 ms` | `15.457 s` | `15.459 s` | `1.08x / 1.08x` | `129.6 MiB` |
| `bundled_w1` (280 loaded, `preload_workers=1`) | `749.5 ms` | `6.955 s` | `7.701 s` | **`2.40x / 2.17x`** | `142.8 MiB` |
| `bundled_w4` (280 loaded, `preload_workers=4`) | `629.5 ms` | `6.972 s` | `7.599 s` | **`2.40x / 2.20x`** | `151.4 MiB` |

**Real `hirbench` cold-to-settled benchmark (`http_ping` + `marshal` + `json_stream`, `read_only=True`, 0 compile workers):**

| Mode | `install` + preload | Settle time | Cold -> settled | Preloaded | Total compiled |
|---|---:|---:|---:|---:|---:|
| `baseline` (`self_accel=False`) | `0.9 ms` | `113.35 s` | `113.35 s` | `0` | `368` |
| `bundled_only` (preloaded hot set, `self_threshold=10**9`) | `1076.5 ms` | `92.31 s` | **`93.39 s` (1.21x)** | `283` (`stubs=1`) | `705` |
| `bundled_sa` (preloaded hot set + live `self_threshold=1000`) | `1074.7 ms` | `170.97 s` | `172.05 s` | `283` (`stubs=1`) | `1,067` |

*(Adding the Wave A feature showcase + post-Wave-B pre-settle pass cut `bundled_only` cold-to-settled time by 27%, from
`127.81 s` down to `93.39 s`. Note also the clear signal between `bundled_only` and `bundled_sa`: once the 88% hot set
is preloaded, eagerly live-compiling ~360 remaining cold-tail compiler functions at `self_threshold=1000` burns compile
thread time on a cold read-only process.)*

---

## 7. Future Directions

### 7.1 Cross-Architecture / Cross-OS Wheel Bundling

Today, each target wheel builds its bundle natively inside that target's installed wheel (`make package` on macOS arm64;
`docker buildx` per arch on Linux). On a single developer machine (e.g., building `linux/amd64` on Apple Silicon or
`linux/arm64` on an `amd64` Linux box), the non-native Docker build runs `bundle` under Rosetta/QEMU emulation (~3-5
min under Rosetta, ~10-20 min under QEMU).

Because HIR, MIR, legalization, `ProfileStore`, and QBE/ASM are pure Python and arch-agnostic above QBE, **most of the
bundling pipeline can already run cross-arch natively on the host**:

- `discover_hot_set` and Wave A profiling can run against `target=Target(target_arch, target_plat, cpu_caps=...)`
  natively on the host — exercising `paal.qbe.<target_arch>` and `paal.asm.<target_arch>` in Python directly to discover
  the target backend's real hot functions and collect real Tier-1 profiles.
- `compile_relocatable(..., target=...)`, `build_relocatable_stubs`, and `_build_ll_stub_part` already support
  cross-arch QBE+ASM emission (enabling `use_deps=True` cross-arch is a 1-line change in `reloc.py` since `DepSet`
  records symbolic specs and releases the host C struct immediately).
- A <1-second probe inside the repaired+stamped target container gives the exact target `epoch` (including the repaired
  `_rt.so` SHA-256) and target layout snapshot.

**The sole substantive blocker is baked CPython / `_rt` struct offsets:**

Lowering (`paal/hir/lowering/*`, `paal/cpy/*`) and especially `paal/llpy/lib/*` bake C struct offsets (e.g.,
`interp_monitors_offset`, `tstate_eval_breaker_offset`, `tstate_tid_offset`, `code_state_*_offset`, `PyObject` and
`_PyInterpreterFrame` offsets) directly as integer immediates into MIR, and cache `_OBJ = object_layout()`,
`_LL = _rt.get_ll_layout()`, `ENTRY = _rt.get_entry_layout()`, etc. as **module-global constants at import time**:

- Across **different OSes** (`darwin/arm64` <-> `linux/amd64` or `linux/arm64`), deep offsets inside `PyThreadState` /
  `PyInterpreterState` (embedding OS-specific `pthread_mutex_t`, `pthread_t`, `sigjmp_buf`, etc.) will differ.
- Across **same-OS different arches** (`linux/amd64` <-> `linux/arm64`), most LP64 glibc offsets align, *but* deep
  offsets like `interp_monitors_offset` (`~0x37ea8`) can still diverge due to arch-specific atomic/alignment padding.

Three pragmatic paths forward (in ascending effort):

1. **Native CI wheel runners (recommended near-term):** Build `linux/amd64`, `linux/arm64`, and `darwin/arm64` wheels on
   native runners (`ubuntu-latest`, `ubuntu-24.04-arm`, `macos-15`). Zero refactoring of `paal/llpy` or lowering layout
   globals, ~2 min wall time in parallel, and native execution of the cross-distro `test` smoke stage.
2. **Fail-closed check-and-allow same-OS cross-compile (low effort):** Have the target container dump its 6 structural
   layout hashes (<1s under QEMU). If all 6 match the host's hashes verbatim, cross-compile natively on the host in
   ~40s using the target's `epoch` and inject into the wheel; if any layout hash differs, fall back cleanly to in-target
   compilation.
3. **Full target-layout injection (medium refactor, enables 1-machine multi-OS cross-bundling):**
   - Replace import-time module-global layout constants (`_OBJ`, `_LL`, `ENTRY`, `_TYPE`, `_LONG`, `_FLOAT`) in lowering
     and `paal/llpy` with an explicit/context-scoped `TargetLayouts` record populated from a 2 KB JSON dump emitted by
     the 1s target-container probe.
   - Select `t_arm64_apple` vs `t_arm64` from `target.platform` in `mir/backend.py` and `vault/mirrewrite.py`.
   - With that, a single Mac or Linux workstation could cross-build all three platform wheel bundles natively in ~2-3
     minutes total, while the target container's `test` stage still validates end-to-end load & execution.

### 7.2 Host-CPU Specialization & Background Upgrade

With `cpu_caps` ranking (`Layer 2 > Layer 3 > Layer 1`, highest matching `cpu_caps` first) already in place:

- Future QBE/ASM ISA extensions (e.g., `amd64` `bmi2`/`avx2`/`popcnt`, `arm64` `lse`/`crc`/`dotprod`) only need a new
  bit constant in `paal/targets.py` and host feature detection.
- Bundled wheels continue shipping `baseline_cpu_caps` for instant cold boot on every machine, while idle background
  recompilation (or user-code compilation on the local machine) writes host-specialized `host_cpu_caps` artifacts into
  Layer 2 (`__pycache__/__paal__`), transparently shadowing Layer 1 on the next run.

### 7.3 Post-Preload `self_accel` Policy Tuning

Our `hirbench real` numbers (`bundled_only` `93.4 s` vs `bundled_sa` `172.1 s` vs `baseline` `113.4 s`) highlight a
clean follow-up tuning lever: when `preload_self=True` has already loaded the 88% bundled hot set, defaulting live
self-acceleration to a much higher `self_threshold` (or `enqueue=False` when Layer 2 is read-only) prevents cold-tail
compiler functions from saturating the compile thread on short/medium processes while still letting long-running
services with writable `__pycache__` opportunistically compile and persist any workload-specific compiler hotspots.
