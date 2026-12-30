# 144 - Converting `paal/_rt` from C++20 to C11

> **Base Commit:** `9c47f5ec`
> **Target Standard:** GNU C11 (`-std=gnu11`, GCC 13+ and Clang 18+, `amd64`/`arm64` Linux and `arm64` Darwin)
> **Interpreter Used for Verification:** Plain `-O3` CPython `3.15.3t` (`--disable-gil`, non-PGO/non-LTO `.venv`)

---

## 1. Motivation & Design Choices

The entire `paal/_rt` native runtime extension (`17 .cc` + `16 .hh`, ~27.8k lines) has been converted from C++20
(`-std=c++20`) to GNU C11 (`-std=gnu11`) with zero external C++ runtime dependency (`libstdc++` and `libgcc_s` are
completely gone from `ldd paal/_rt*.so`), while preserving human readability, maintainability, compile-time type safety,
and zero regressions.

Three core mechanisms replace the C++ features `_rt` actually used:

1. **RAII via GNU/Clang `__attribute__((cleanup(...)))` (`paal/_rt/raii.h`):**
   - `PYREF` (`pyref_cleanup`, `pyref_take`, `pyref_reset`) replaces `PyRef`.
   - `PY_MUTEX_GUARD`, `PY_MUTEX_NO_DETACH_GUARD`, `THREAD_LOCK_GUARD`, and `RUNTIME_LOCK_GUARD` replace lock guards.
   - `ACTIVE_CODE_GUARD`, `FRAMELESS_GUARD`, `STACKREF_ARRAY`, `LIST_COPY_GUARD`, and `AUTO_VEC` / `AUTO_HSET` /
     `AUTO_HMAP` handle scoped execution state, stackref scratch buffers, list-copy locking, and temporary containers
     automatically on every early return.
2. **Codegen-backed `RT_METHOD` / `RT_HELPER` registry (`paal/_rt/registry.h`, `paal/tools/rt/gen.py`):**
   - Each `.c` file keeps its registered C functions `static` and writes the exact same `RT_METHOD(...)` /
     `RT_HELPER(...)` footer macros directly below each definition.
   - `registry.h` validates `PyMethodDef.ml_flags` against the C function pointer signature at compile time using C11
     `_Generic` + `_Static_assert` (`RT_CFUNC_KIND` / `RT_FLAGS_KIND` / `py_cfunc`), catching signature mismatches at
     compile time just like the C++ overloaded templates did.
   - `python -m paal.tools.rt.gen` (wired into `Makefile` `gen` / `fgc` as `gen-rt-registry`) scans `paal/_rt/*.c`
     (ignoring comments), rejects duplicate method/helper names or symbols, and emits the sorted `paal/_rt/_registry.c`
     marked `// @paal-generated` (tracked automatically in `.gitattributes`).
3. **Clean internal names without `paal_` prefixes:**
   - All translation units build with `-fvisibility=hidden` (with `PyMODINIT_FUNC PyInit__rt` remaining the sole
     exported dynamic symbol), avoiding `dlsym` namespace pollution without needing verbose `paal_` prefixes on internal
     symbols.

---

## 2. Container, Atomics, TLS, and Allocator Replacements

- **Typed containers (`paal/_rt/vec.h`, `paal/_rt/htab.h`):**
  - `VEC_DEFINE(TypeName, ElemType, prefix)` provides type-safe dynamic arrays with `AUTO_VEC` cleanup and shared
    definitions (`PtrVec`, `PyObjVec`, `U8Vec`, `U32Vec`, `U64Vec`, `I64Vec`, `UptrVec`, `SsizeVec`, `StackRefVec`).
  - `HSET_DEFINE` / `HMAP_DEFINE` provide open-addressed linear-probing hash sets/maps with an explicit `uint8_t *states`
    array (`EMPTY` / `OCCUPIED` / `TOMBSTONE`) so every key value including `0` and `-1` is valid without reserved
    sentinels, plus `AUTO_HSET` / `AUTO_HMAP` cleanup.
- **Code arena allocator (`paal/_rt/codememory.c`):**
  - Replaced the only `std::map` + `std::set` + `std::unordered_map` usage in `_rt` with:
    1. A sorted flat `CodeChunkVec` (`chunks_by_base`) with binary search (`chunks_upper_bound`),
    2. An iterative intrusive randomized treap per `CodeChunk` keyed by `FreeRun::offset` for `O(log F)` neighbor
       coalescing on free (`treap_split` / `treap_merge` / `treap_find_neighbors`), and
    3. Intrusive doubly-linked per-size-class free-bin lists (`FreeRun *bins[CODE_BINS]`) for `O(1)` bin removal and
       zero heap allocations when splitting or coalescing runs (eliminating `BinKey` and `chunks_by_id`).
- **Thread-local destructors (`paal/_rt/hir_frames.c`, `paal/_rt/reclaim.c`):**
  - Replaced C++ `thread_local` destructors with POSIX `pthread_key_create` + `pthread_once` (`tls_frameless_deopt` and
    `ThreadCodeState` exit detachment), keeping `_Thread_local` (`RT_TLS_FAST`) pointers on the hot path and avoiding
    `<threads.h>` (absent on Darwin).
  - Allocated 64-byte-aligned `ThreadCodeState` via `posix_memalign(&ptr, 64, sizeof(ThreadCodeState))`.
- **Atomics & timing (`<stdatomic.h>`, `<time.h>`):**
  - Replaced `std::atomic<T>` with C11 `_Atomic T` and `atomic_*_explicit`, `std::chrono::steady_clock` with
    `clock_gettime(CLOCK_MONOTONIC, ...)`, and `std::this_thread::sleep_for` with `nanosleep`.
- **Exception-free OOM propagation:**
  - Removed all `try`/`catch` blocks and `throw std::bad_alloc()` (notably `MarkBitmap` and `verify_candidates_stw` in
    `gc.c`, which now pre-allocate buffers before mutating object state and clear `GC_BIT_CANDIDATE` via cleanup guard
    before leaving STW).
- **Build & tooling updates:**
  - Switched `setup.py` (`language='c'`, `-std=gnu11`, `-Wvla`, `paal_rt_source_hash.h`, removed
    `-fvisibility-inlines-hidden`), `CMakeLists.txt` (`LANGUAGES C`), `MANIFEST.in`, `pyproject.toml`, `Makefile`
    (`gen-rt-registry`, `clang-tidy`), `paal/tools/clangtidy.py`, and `.clang-tidy` (dropped C++-only
    `cppcoreguidelines-*`/`modernize-*` checks and Annex-K/cleanup false positives).
  - Updated `paal/hir/tests/test_direct_entries.py` and `paal/tests/test_footprint.py` from C++ `rt::*` demangled
    symbols to plain C symbol names.
  - Final footprint: `18 .h` + `18 .c` (including `_registry.c`), `29,622` total lines (`29,313` hand-written).

---

## 3. Binary, ABI, and Compiler Audit

- **Dynamic symbols (`nm -D --defined-only paal/_rt*.so`):**
  - Exports **only** `PyInit__rt` (eliminating the leaked C++ `_ZSt19piecewise_construct` symbol).
- **Shared library dependencies (`ldd paal/_rt*.so`):**
  - Links only `libc.so.6` (`linux-vdso.so.1`, `ld-linux-x86-64.so.2`) — **zero** `libstdc++.so.6` and **zero**
    `libgcc_s.so.1`.
- **API & helper parity:**
  - `dir(_rt)`: **114 / 114** exact match (`CodeMemory`, `ProfileStore`, `RawWords` + 111 module methods).
  - `_rt.get_helper_addrs()`: **30 / 30** exact match (within the `<= 30` budget).
  - `_rt.get_build_info()['rt_source_hash']`: non-empty, derived from `.c`/`.h` sources via `paal_rt_source_hash.h`.
- **Cross-compiler & Darwin checks:**
  - All 18 `.c` files compile with **0 warnings / 0 errors** under `-std=gnu11 -Wall -Wextra -Wno-unused-parameter -Wvla -Werror` on:
    - `gcc` (Linux and `-U__linux__` Darwin simulation),
    - `clang` (Linux and `-U__linux__` Darwin simulation).
  - Verified setuptools release (`-O3 -flto=auto`), setuptools debug (`PAAL_BUILD_DEBUG=1`), and CMake (`LANGUAGES C`)
    builds.
  - `make clang-tidy`: 39 static-analyzer findings (0 errors; 13 of 18 `.c` files at 0 warnings including `_registry.c`).

---

## 4. Verification Results

All builds and test runs were executed with parallelism capped at `<= 8` vcores on plain `-O3` CPython `3.15.3t`:

| Suite | Command | Result |
| --- | --- | --- |
| Format, codegen, lint, mypy | `make fgc` | Pass (`flake8`, `ruff`, `mypy` across 1,346 files; `_registry.c` unchanged) |
| Targeted `_rt`, GC, reclaim, codegen | `./python -m pytest -n 8 -q paal/tools/rt/tests paal/tests/test_pin.py paal/tests/test_symbols.py paal/tests/test_clean.py paal/gc/tests paal/hir/tests/test_deopt_vm.py paal/hir/tests/test_struct.py paal/hir/tests/test_protocol_entries.py paal/tests/test_code_reclaim.py` | **120 passed, 2 skipped** |
| Footprint & stepped symbol check | `./python -m pytest -v paal/tests/test_footprint.py paal/hir/tests/test_direct_entries.py -k '...'` | **2 passed** |
| Strict refcount audit (`--hir-refs 8`) | `./python -m pytest --hir-refs 8 -n 8 -q paal/hir/tests paal/llpy/tests` | **903 passed, 1 skipped** (0 refcount errors; `test_direct_entries` updated and re-verified; 2 `test_protocol_entries` failures diagnosed as pre-existing `dict.__subclasses__()` `tp_version_tag mod 4096` collision at `-n 8` and 1 `test_store_subscr_and_waiting` failure diagnosed as pre-existing cross-test `reprofile_sites` state under `--hir-refs 8`) |
| Main suite (`--skip-backends`) | `./python -m pytest --skip-backends -n 8 -q` | **3,134 passed, 6 skipped, 1 xfailed, 214 subtests passed** (0 failures) |
| Hookless suite | `./python -m pytest --hookless -n 8 -q paal/tests --ignore=paal/tests/test_hookless.py` | **685 passed, 29 skipped** (0 failures) |
| CPython differential soak (hooked + direct) | `./python -m paal.tools.soak --engine hir --direct-entries --jobs 4 --compile-workers 0` | **24 modules, 0 differing** (2 known) |
| CPython differential soak (hookless + direct) | `./python -m paal.tools.soak --engine hir --hookless --direct-entries --jobs 4 --compile-workers 0 test.test_json test.test_collections test.test_dataclasses test.test_functools test.test_generators test.test_weakref` | **6 modules, 0 differing** |
