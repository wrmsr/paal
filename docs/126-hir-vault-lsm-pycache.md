# 126 - HIR Vault: LSM Packfiles, Root-Package `__pycache__/__paal__`, Live `.py`/`.pyc` GC, and `VaultConfig`

## Summary

Redesigned `paal/hir/vault` from a 1-file-per-function / 1-file-per-stub manual directory cache (`FORMAT_VERSION = 9`)
into an LSM packfile store rooted by default in each root package's `__pycache__/__paal__/10/` directory (with
CPython `.pyc` semantics), live `.py`/`.pyc` dead-code GC during non-blocking compaction, fast epoch fingerprinting,
full `VaultConfig` / `paal.install(vault=...)` / `python -m paal --vault` wiring (off by default, zero eager imports),
and a `python -m paal.hir.vault` maintenance CLI.

---

## Architecture & Changes

### 1. Fast Epoch Fingerprinting (`paal/hir/vault/epoch.py`)

- Bumped `CACHE_FORMAT_VERSION` from `9` to `10`.
- Added `EpochMode = Literal['fast', 'content']` (default `'fast'`):
  - When `paal.__about__.__revision__` is build-stamped (e.g. via `paal/tools/stampdist.py`), `'fast'` hashes the build
    stamp directly with zero `.py` filesystem walk.
  - Otherwise (editable dev checkout), `'fast'` uses `os.scandir` to fingerprint `_rt` and `paal`'s `.py` tree by
    `(st_size, st_mtime_ns)` instead of reading and SHA-256 hashing ~700 `.py` files on every cold boot.
  - `'content'` preserves full SHA-256 content hashing when explicitly requested.

Measured on Linux `x86_64` (CPython `3.15.3t` plain `.venv`):

| Mode | Revision stamp | `compute_epoch()` time | Speedup vs `content` |
| --- | --- | ---: | ---: |
| `content` (full SHA-256) | `None` | `37.27 ms` | `1.0x` |
| `fast` (`scandir` stat) | `None` | `7.97 ms` | `4.7x` |
| `fast` (build-stamped) | `'stamped0'` | `0.50 ms` | `74.5x` |

### 2. Self-Indexed Immutable LSM Packfiles (`paal/hir/vault/pack.py`, `artifact.py`, `store.py`, `stubs_cache.py`)

- Replaced individual `.pcc` / `.pprof` / `stubs_<arch>.pcc` / `ll_<arch>/<name>.pcc` files with immutable
  self-indexed `.pvpack` files (`PACK_MAGIC = b'PAALPK01'`, `CACHE_FORMAT_VERSION = 10`):
  - Filename: `p-<arch>-<epoch>-L<level>-<uuid7>.pvpack` (`L0` incremental delta pack, `L1` compacted base pack).
  - Binary layout: `[28B header + arch + epoch][zstd/raw entry payloads][zstd/raw string table + sorted index][40B footer]`
    with independent CRC32 checks on header, footer, index, and each payload.
  - Unified `EntryKind` (`ARTIFACT`, `PROFILE`, `ENTRY_STUBS`, `LL_STUB`) so compiled functions, profiles, direct-entry
    stubs, and all `llpy` stubs batch into packfiles instead of creating hundreds of tiny files.
  - Artifacts key by `(code_digest, variant_subkey)` (16-byte SHA-256 of `(variant, watch_dicts_refs)`) with
    `ENTRY_FLAG_HELD_BACK`, allowing hooked and hookless variants written by concurrent processes to coexist cleanly
    without clobbering each other and preventing `held_back` compiles from shadowing settled compiles.
  - `PackReader` shares one refcounted file descriptor across threads using stateless `os.pread` (lock-free concurrent
    reads under free-threaded 3.15t).
  - `PackStore` (and backward-compatible `DiskCacheStore` storing under `<root>/10/`) buffers writes in a clean-heap-safe
    memtable (default `flush_entries=32`, `flush_bytes=256 KiB`), flushes atomically via `.tmp.*` + `os.replace` on batch
    cap / runtime idle / `uninstall()` / `shutdown()` / `atexit`, retries once on `ENOENT` after concurrent compaction,
    and degrades silently to read-only on `OSError`/`PermissionError` (`.pyc` semantics).
  - `artifact.py` now compresses standalone blobs with stdlib `compression.zstd` (`_FLAG_ZSTD`) while decoding both
    `_FLAG_ZSTD` and legacy `_FLAG_ZLIB`; inside `.pvpack` files artifacts are stored uncompressed (`compress=False`) so
    the packfile compresses each payload once with `zstd`.

### 3. Non-Blocking Compaction & Live `.py`/`.pyc` Dead-Code GC (`paal/hir/vault/compact.py`)

- `compact_pack_dir()` acquires an advisory `fcntl.flock` on `<pack_dir>/.compact.lock` (non-blocking during automatic
  compaction so writers/readers never block), deduplicates entries newest-first (preserving non-`HELD_BACK` over
  `HELD_BACK` and enforcing `max_variants`), streams raw compressed payloads directly into a single new `L1` pack (zero
  recompression), unlinks superseded packs **oldest-first** (`L1` then oldest `L0` -> newest `L0`, preventing any
  stale-read window for concurrent lock-free readers), prunes stale-epoch packs for the current `arch` (leaving foreign
  architectures untouched), and cleans stale `.tmp.*` files older than 1 hour.
- **Live `.py`/`.pyc` GC:** Each `ARTIFACT` / `PROFILE` entry records `(source_relpath, source_mtime_ns, source_size)`
  in the pack index:
  1. Untouched `.py` files (`(mtime_ns, size)` matches) are kept via a single `os.stat` with zero parsing/compiling.
  2. Modified `.py` files load live `code_digest`s from their fresh `.pyc` (validating `MAGIC_NUMBER` + timestamp/size
     or SipHash `source_hash`) or fall back to `compile(source, src_path, 'exec', dont_inherit=True)`: unchanged
     functions stay and get their stat stamp refreshed; edited/deleted functions are dropped.
  3. Deleted `.py` files drop all entries unless a sourceless `.pyc` exists (in which case live `.pyc` digests govern).
  4. Mid-save `SyntaxError` / `OSError` files and synthetic `<string>` / `exec()` entries (`source_relpath == ''`) fail
     conservatively and are kept.
  5. Optional `max_bytes` enforces an exact encoded `.pvpack` byte ceiling by evicting oldest code/profile entries first.

### 4. Root-Package `__pycache__/__paal__/<ver>/` Routing (`paal/hir/vault/routing.py`)

- `VaultRouter` routes any `(code, dicts)` to `<root_pkg_dir>/__pycache__/__paal__/10/` (or mirrors under
  `sys.pycache_prefix` when set), matching CPython `.pyc` semantics:
  - Submodules (`pkg.sub.mod`) route to their root package `pkg/__pycache__/__paal__/10/`.
  - Multi-dir PEP 420 namespace packages match `code.co_filename` against `spec.submodule_search_locations`.
  - Top-level modules and scripts (`__main__`) route to their script/module directory (and `python -m pkg.mod` routes to
    `pkg`).
  - `paal`'s direct-entry and `llpy` stubs route to `paal/__pycache__/__paal__/10/`.
  - `sys.dont_write_bytecode = True` switches pycache stores to read-only; read-only directories degrade silently to
    read-only (spilling to optional `fallback_dir` if configured); directories are never created on cache miss.

### 5. `VaultConfig`, Runtime Hooks, & Maintenance CLI

- **`paal/config.py` & `paal/__init__.py`:** Added stdlib-dataclass `VaultConfig` (zero imports of `paal/hir/vault`) and
  `InstallConfig.vault: VaultConfig | None = None`, re-exported lazily from `paal`.
- **`paal/engines.py` & `paal/api.py`:** Added `vault: VaultConfig | bool | None = None` to `install()` (off by default)
  and wired `install_from_config()`. Constructed `CachingHirEngine` dynamically through
  `EngineRegistry.make_vault_engine()` (`importlib.import_module`) so `paal.api` keeps zero static dependency on
  `paal.hir` (preserving `paal.rote` independence and lazy-import startup).
- **`paal/runtime.py` & `paal/clean.py`:** Added optional `on_idle()` / `on_shutdown()` engine lifecycle hooks (called
  on queue drain, `_drain_sync`, `uninstall()`, and `shutdown()`). Fixed a latent bug in `paal/clean.py:take_scratch_deferred()`
  where rebinding `_SCRATCH_TLS.deferred = []` orphaned deferred clean-heap callbacks queued after an inner
  `run_scratch()` inside multi-worker `_SlotDispatcher` runs (now clears the existing list in place).
- **`paal/cli.py` & `paal/autoload.py`:** Added `--vault` / `--no-vault`, `--vault-dir`, `--vault-read-only`, and
  `--vault-no-compact` CLI options (off by default), plus `PAAL_CONFIG` JSON support via `VaultConfig`.
- **`paal/hir/vault/cli.py` & `__main__.py`:** Added `python -m paal.hir.vault {info,compact,clean}` maintenance CLI.

---

## Verification

- `make fgc` (`fixdocstrings`, `ruff`, AOT dataclasses + 26 matchers, `flake8`, `mypy` across 1,227 files): **0 issues**.
- `./python -m pytest -v -n 16 paal/hir/vault/tests paal/tests/test_import.py paal/tests/test_cli.py paal/tests/test_autoload.py paal/tests/test_clean.py paal/hir/tests/test_independence.py paal/tests/test_code_reclaim.py paal/hir/tests/test_lifetime.py`:
  **127 passed, 0 failed** (including `test_lsm_vault.py`, `test_clean.py[vault]`, `test_clean.py[hir-workers]`,
  `test_import_and_install_are_lazy`, `test_nothing_rote_imports_reaches_hir`, and `test_cli_vault_dir_train_and_reload`).
- `./python -m pytest -q -n 16 --hir-refs 8 paal/hir/vault/tests paal/tests/test_pin.py paal/hir/tests/test_cross_arch.py paal/tests/test_debug_mode.py`:
  **72 passed, 2 skipped, 0 failed**.
- `./python -m paal.tools.soak --jobs 8`: 23/24 modules identical to plain (`2 known`); `test.test_dataclasses` hit the
  pre-existing lazy-engine-import vs `import_fresh_module('typing')` startup race and passed cleanly in isolation
  (`./python -m paal.tools.soak test.test_dataclasses`: 285 tests x3, 670 compiles, 172 optimizing, **0 differing**).

## Not Done / Deferred

- Vault remains **off by default** (`vault=None`); enabling by default and pairing with live `self_accel` are deferred.
- Pack-level shared `ObjRef`/`ValidationRecord` interning & deduplicated preload validation (for further disk/preload
  reduction) can layer directly on top of the `.pvpack` container in a follow-up.
- Real `arm64` hardware (`qemu-aarch64` / macOS) execution was not run in this block (cross-arch `amd64` + `arm64`
  assembly and relocation tests passed on `x86_64`).
