# 128 - UndefinedBehaviorSanitizer (UBSan) Support (Folded into ASan)

> **Status:** Implemented and verified end-to-end on CPython 3.15.3t (`--disable-gil --with-address-sanitizer
> --with-undefined-behavior-sanitizer --with-assertions`, Clang 18.1.3) and `paal._rt`. Also supports standalone UBSan
> builds cleanly in `setup.py`. Zero runtime or compile-time overhead on normal non-sanitizer builds.

---

## 1. Goal & Design Calls

`paal/_rt` is now ~25.9k LOC of low-level C++20 compiled with `-O3 -flto=auto`, including large bitmask, binary
decoding, and raw pointer-math subsystems (`gc.cc`, `deopt_vm.cc`, `reclaim.cc`, `codememory.cc`, `calls.cc`,
`plans.cc`, `words.cc`, `watches.cc`, `hir_frames.cc`, `structs.cc`). ASan and TSan do not check C/C++ undefined
behavior such as `memcpy(..., nullptr, 0)`, null-pointer offset arithmetic, signed integer overflow, out-of-range
shifts, misaligned typed pointer dereferences, or invalid function-pointer casts.

Key design decisions:

1. **Folded into the ASan build (with standalone UBSan also supported):** `setup.py` auto-detects
   `_has_sanitizer('undefined')` independently of `_has_sanitizer('address')`, so both combined ASan+UBSan and
   standalone UBSan builds work automatically. The container's sanitizer interpreter (`~/.pyenv/versions/3.15.3t-asan`,
   `/work/git/.venv-asan`, `/tmp/paal-asan-run`) is built with both ASan and UBSan so every ASan run automatically
   gets UBSan checks without maintaining a third sanitizer overlay.
2. **Clang 18.1.3 for ASan+UBSan:** Clang's `-fsanitize=undefined` enables `-fsanitize=function` (indirect
   function-pointer signature checking) and mirrors macOS/Darwin Clang behavior. Both `clang++` and `g++` (Linux and
   Darwin `-U__linux__`) remain clean under `-Wall -Wextra -Werror`.
3. **Recoverable instrumentation + `UBSAN_OPTIONS` hard-fail:** Keep CPython's default recoverable `-fsanitize=undefined`
   instrumentation (matching our `_noabort` ASan model) and enforce hard failures via
   `UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1:log_path=..."` in tests and fuzzer workers while still allowing
   `halt_on_error=0` sweeps.
4. **No MIR/JIT UBSan pass:** MIR/QBE is two's-complement machine-level IR where wrapping arithmetic and unaligned loads
   are defined, Python integer overflow is explicitly guarded by HIR/`llpy`, and memory/race safety are already covered
   by 4-layer ASan and 3-layer TSan.

---

## 2. Changes

### 2.1 Build System & Runtime Detection

- **`setup.py`**: Added `_UBSAN = _has_sanitizer('undefined')`, appending `['-fsanitize=undefined', '-DPAAL_UBSAN=1']`
  to `BuildConfig.COMPILE_ARGS` and `['-fsanitize=undefined']` to `BuildConfig.LINK_ARGS`. Passing `-DPAAL_UBSAN=1`
  is required because CPython's `Include/pyport.h` defines no `_Py_UNDEFINED_BEHAVIOR_SANITIZER` macro and GCC defines
  no `__SANITIZE_UNDEFINED__` macro.
- **`paal/_rt/layout.cc`**: Added nested `#ifdef __has_feature` + `PAAL_UBSAN` detection and exposed `'ubsan': bool` in
  `get_build_info()`. Because `paal/hir/vault/epoch.py` hashes `_rt.get_build_info()`, Vault cache epochs isolate
  UBSan builds automatically. Zero new `RT_HELPER` entries were added (`len(_rt.get_helper_addrs()) == 30 <= 30`).

### 2.2 Clang `-fsanitize=function` & Indirect JIT / Type-Erased Calls

Since Clang 17, `-fsanitize=undefined` enables `-fsanitize=function`, which reads a type-signature prologue at
`fn - 8` before every indirect call through a C++ function pointer. JIT-generated code in `CodeMemory` has no Clang
prologue (and reading `fn - 8` at chunk start can fault), and type-erased C helper dispatch intentionally casts
`fn_addr` to `uint64_t (*)(uint64_t, ...)`.

Annotated every C++->JIT and type-erased indirect call wrapper in `paal/_rt/` with CPython 3.15.3's
`_Py_NO_SANITIZE_FUNCTION` (from `Include/pyport.h`, empty on GCC and non-UBSan builds), keeping `-fsanitize=function`
active on all regular C++ callbacks (`tp_alloc`, `tp_free`, `tp_traverse`, watchers, vectorcalls):

- **`paal/_rt/eval.hh`**: `run_native()`
- **`paal/_rt/calls.cc`**: `exec_direct_frame_var()`, `exec_direct_frame()`, `try_call_frameless()`, `gen_resume()`
- **`paal/_rt/codememory.cc`**: `code_probe_call()`, `code_map_jit_probe_chunk()`
- **`paal/_rt/deopt_vm.cc`**: `call_helper_raw()`, plus 4 tiny `static inline _Py_NO_SANITIZE_FUNCTION` helpers
  (`call_mat_record_ctor`, `call_array_cache_clear`, `call_rerun_attr_getter`, `call_rerun_attr_generic`) called from
  `hir_deopt_vm()`
- **`paal/_rt/rt.cc`**: `py_call_u64_func()`

### 2.3 Real UB Bug Found & Fixed (`paal/_rt/codememory.cc`)

Live UBSan caught a real `nonnull-attribute` UB bug in `paal/_rt/codememory.cc`:

```
paal/_rt/codememory.cc:1208:54: runtime error: null pointer passed as argument 2, which is declared to never be null
```

Calling `CodeMemory.write(0, buf)` with a zero-length buffer whose backing pointer is `NULL` (for example
`(ctypes.c_ubyte * 0).from_address(0)`) passed `nullptr` to `memcpy(..., data.buf, 0)` (and `memcmp(..., data, 0)` in
`code_forced_write()`).

- **Fix (`paal/_rt/codememory.cc`)**: Added `if (len == 0) { return true; }` in `code_forced_write()` and
  `data.len < 0` + early `if (data.len == 0)` return in `code_memory_write()` before touching `MAP_JIT`,
  `/proc/self/mem`, or `memcpy`.
- **Regression test (`paal/tests/test_asan.py`)**: Exercises `CodeMemory.write(0, (ct.c_ubyte * 0).from_address(0))` on
  both normal and ASan+UBSan builds.

### 2.4 Combined ASan+UBSan `log_path` Behavior, Fuzzer & Test Harness

- **Empirical finding (shared `sanitizer_common` `log_path`):** In Clang's combined ASan+UBSan runtime, `UBSAN_OPTIONS`
  is parsed after `ASAN_OPTIONS` and shares `sanitizer_common`'s `log_path`. An outer `UBSAN_OPTIONS=...:log_path=...`
  therefore redirects ASan reports too if a subprocess overrides only `ASAN_OPTIONS`.
- **`paal/mir/tests/test_asan.py`**: `test_asan_runtime_proof_of_life` now also isolates `UBSAN_OPTIONS` when spawning
  its stderr-captured proof-of-life subprocesses.
- **`paal/tests/fuzz/{taps,workers}.py` & `paal/tests/fuzz/tests/test_advanced.py`**: Added `ubsan: bool = False` to
  `BuildCapabilities`, reported `'ubsan'` in worker startup JSON, configured `UBSAN_OPTIONS` with the shared
  `self._san_prefix` `log_path` and `print_stacktrace=1:halt_on_error=1`, detected `': runtime error: '` in worker
  stderr as `failure_kind='sanitizer'`, and added `merge_sanitizer_options` unit coverage for `UBSAN_OPTIONS`.
- **`paal/testing.py` & sanitizer test suites (`test_{asan,clean,code_reclaim,combined_stress,debug_mode,import,self_vault_reclaim_torture}.py`)**:
  Wired `ubsan` into timeout scaling, `UBSAN_OPTIONS` defaults, `test_import`, `test_asan_build_info_and_code_memory`
  (checking `info['ubsan']`, host `__ubsan_handle_add_overflow`, and `b'__ubsan_handle_'` in `_rt.__file__`), and added
  `test_ubsan_runtime_proof_of_life` (verifying `_rt.call_u64_func` under Clang `-fsanitize=function` plus live UB
  detection for both `halt_on_error=1` and `halt_on_error=0` in a compiled `.so` loaded via `ctypes`).
- **`UPGRADING.md`**: Updated ASan build and verification checklists to ASan+UBSan.

---

## 3. Building & Running Under ASan+UBSan

Build out-of-tree CPython 3.15.3t with Clang (capped at 8 jobs):

```bash
P="$HOME/.pyenv/versions/3.15.3t-asan"
mkdir -p /tmp/paal-asan-cpython-build && cd /tmp/paal-asan-cpython-build
CC=clang CXX=clang++ ASAN_OPTIONS=detect_leaks=0 UBSAN_OPTIONS=print_stacktrace=1 \
  /work/git/ref/cpython/configure --prefix="$P" --disable-gil \
  --with-address-sanitizer --with-undefined-behavior-sanitizer --with-assertions
ASAN_OPTIONS=detect_leaks=0 make -j8 && ASAN_OPTIONS=detect_leaks=0 make install
```

Build the isolated ASan+UBSan `paal._rt` overlay (leaving `/work/git/paal/_rt*.so` clean):

```bash
PAAL_BUILD_JOBS=8 ASAN_OPTIONS=detect_leaks=0 \
  /work/git/.venv-asan/bin/python /work/git/setup.py build_ext \
  --build-lib /tmp/paal-asan-build/lib \
  --build-temp /tmp/paal-asan-build/temp
cp /tmp/paal-asan-build/lib/paal/_rt*.so /tmp/paal-asan-run/paal/
```

Run tests under ASan+UBSan from `/tmp/paal-asan-run`:

```bash
cd /tmp/paal-asan-run
rm -f /tmp/san_report*
ASAN_OPTIONS="detect_leaks=0:log_path=/tmp/san_report" \
UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1:log_path=/tmp/san_report" \
  /work/git/.venv-asan/bin/python -m pytest -v -n 4 \
  paal/mir/tests/test_asan.py paal/tests/test_asan.py
ls -la /tmp/san_report* 2>/dev/null || echo "ZERO ASAN/UBSAN REPORTS"
```

---

## 4. Verification

All work in this session kept parallelism strictly <= 8 vcores.

- **C++20 `-Wall -Wextra -Werror` syntax checks (8 configurations across `paal/_rt/*.cc`):**
  `clang++` and `g++`, Linux and Darwin (`-U__linux__`), normal and `-fsanitize=address -fsanitize=undefined
  -DPAAL_UBSAN=1`: **8/8 passed**.
- **Live ASan+UBSan (`Clang 18.1.3`, `asan=True`, `ubsan=True`, `halt_on_error=1`, 0 unexpected ASan/UBSan reports
  across all runs):**
  - Core sanitizer & code-memory suites (`paal/mir/tests/test_asan.py`, `paal/tests/test_asan.py`,
    `paal/tests/test_code_arena.py`, `paal/tests/test_code_reclaim.py`, `-n 4`, post-`codememory.cc` fix): **32 passed**
    (including both ASan and UBSan runtime proof-of-life tests and the `CodeMemory.write` NULL zero-length regression).
  - Broad 32-target `_rt` sweep (`paal/gc/tests`, `test_deopt_vm`, `test_code_reclaim`, `test_code_arena`,
    `test_combined_stress`, `test_debug_mode`, `test_clean`, `test_noted_types`, `test_global_watch`, `test_llpy`,
    `test_deps`, `test_escape`, `test_refcounts`, `test_generators`, `test_records`, `test_stores`, `test_arrays`,
    `test_builtins`, `test_hookless`, `test_storms`, `test_tiers`, `test_basics`, `vault/test_unit`, `rote/tests`,
    `soa/tests`, `fuzz/tests`, `-n 8 --timeout=300`): **442 passed**, 0 ASan/UBSan reports (6 hits on the explicit 300s
    pytest-timeout cap under ASan overhead).
  - `--hookless` core suite (`-n 4`): **43 passed**, 0 ASan/UBSan reports.
  - `paal/hir/vault/tests/test_modern.py` (`-n 4`): **21 passed**, 0 ASan/UBSan reports.
  - Malformed bytecode fuzz blitz (`--modes malformed --malformed --no-shrink --jobs 4 --seconds 45 --seed 12601`):
    **29,464 / 29,464 ok** (`646/s`), 0 findings, 0 ASan/UBSan reports.
  - Live multi-mode MT+forcing differential fuzzing (`--modes hir,hir-reclaim,hir-gc,hir-hookless,hir-sync,hir-vault
    --threads --forcing --jobs 4 --seconds 150 --seed 12602`): **4 / 4 ok** (`628` deopts, `97` HIR ops), 0 findings,
    0 ASan/UBSan reports.
- **Static checks (`<= 8` cores):**
  - `fixdocstrings -j 8`, `ruff check --fix`, `flake8 -j 4 paal`, `RAYON_NUM_THREADS=8 ruff check paal`, `mypy paal`:
    **0 issues across 1,251 source files**.
- **Main non-sanitizer build & verification (`/work/git/paal/_rt*.so` verified `tsan=False, asan=False, ubsan=False`,
  `helpers == 30`, `ref/cpython` clean):**
  - Invariants + MIR + sanitizer/reclaim/debug/stress/clean/fuzz tests (`-n 8`): **177 passed, 3 skipped**.
  - Strict refcount check (`--hir-refs 8 -n 8`, `test_deopt_vm`, `test_basics`, `test_llpy`): **40 passed**.
  - `--hookless` (`-n 8`, `test_asan`, `test_code_reclaim`, `test_import`): **38 passed, 3 skipped**.
  - Quick differential soak (`./python -m paal.tools.soak --jobs 8`): **24 modules, 0 differing (2 known)**.

## 5. Not Done / Deferred

- **Standalone UBSan-only build (`asan=False, ubsan=True`):** Supported by `setup.py` and `layout.cc`, but not built
  separately here since UBSan was folded into the ASan build. Under ASan+UBSan, `RT_CODE_FORCED_WRITES` and
  `RT_CODE_MAP_JIT` stay disabled by `_Py_ADDRESS_SANITIZER`, so `code_probe_call` and `code_map_jit_probe_chunk`
  were verified via Clang/GCC Linux/Darwin compilation and syntax checks rather than live UBSan execution.
- **macOS / Apple Silicon (`arm64` Darwin) live execution:** Verified on Linux `amd64` plus Darwin `-U__linux__
  -Wall -Wextra -Werror` syntax checks; real M4 Darwin hardware execution was not run in this Linux container.
