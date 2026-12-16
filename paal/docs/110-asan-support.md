# 110 - AddressSanitizer (ASan) Support for Free-Threaded PAAL

> **Status:** Implemented and verified end-to-end across CPython 3.15.3t, `paal._rt` (including `Arena` redzoning and QSBR-safe poisoning), persistent Vault relocatable code, and all JIT-emitted machine code (HIR, `llpy`, `entries`, `rote`, and raw MIR). Zero runtime or compile-time overhead on normal non-ASan builds.

## 1. Goal & Scope

Without JIT-level instrumentation, AddressSanitizer only observes CPython and `paal._rt` C++ code, and **cannot detect out-of-bounds accesses, stack buffer overflows, or use-after-free bugs performed by JIT-generated machine code or inside PAAL's custom `Arena` slab allocator**. Adding full ASan support mirrors PAAL's TSan architecture (`paal/docs/107-tsan-support.md`) across four layers:

1. An ASan-instrumented free-threaded CPython 3.15.3t interpreter (`--disable-gil --with-address-sanitizer --with-assertions`).
2. An ASan-instrumented `paal._rt` C++ extension exposing the host `libasan` / `libclang_rt.asan` ABI hooks and integrating redzones + QSBR-safe shadow poisoning into `Arena` slabs and struct deallocation.
3. A MIR instrumentation pass (`paal/mir/asan.py`) wired into `paal/mir/backend.py:assemble()` that instruments every JIT load, store, `CasB`, and start-block stack `Alloc` before QBE emission.
4. Persistent Vault integration (`paal/hir/vault/{reloc,loader}.py`) so relocatable HIR bodies, frameless/unboxed entries, entry stubs, and `llpy` stubs are also ASan-instrumented, route ASan hooks through `$__pt` across ASLR, and exclude ASan shadow VMAs from `/proc/self/maps` pointer-leak auditing.

---

## 2. Architecture

### 2.1 ASan CPython 3.15.3t Build & Allocator Semantics

CPython 3.15.3t is built out-of-tree from the official 3.15.3 release sources with:

```bash
./configure --prefix="$HOME/.pyenv/versions/3.15.3t-asan" \
  --disable-gil --with-address-sanitizer --with-assertions
make -j8 && make install
```

`--with-pydebug` is intentionally omitted because `Py_REF_DEBUG` conflicts with PAAL's inline refcounting assumptions.

Key runtime notes on free-threaded CPython 3.15.3t + ASan:
- CPython intentionally leaves certain bootstrap globals unfreed on interpreter shutdown, so LeakSanitizer should be disabled when running CPython/pytest (`ASAN_OPTIONS=detect_leaks=0`).
- Free-threaded CPython still uses mimalloc (`WITH_MIMALLOC` without `MI_TRACK_ASAN`) for Python objects because QSBR allows lock-free optimistic refcount reads on recently freed objects; all C/C++ heap allocations (`malloc`/`calloc`/`new`, `RawWords`, `ProfileStore`, `PaalCodeState`, `PaalDepBlock`, `PaalVirtPool`, etc.) go through ASan's redzoned, quarantined allocator, and `paal/_rt/arena.cc` provides its own QSBR-safe ASan redzoning and poisoning.
- A separate venv (`/work/git/.venv-asan`, gitignored) and isolated overlay directory (`/tmp/paal-asan-run`, symlinking `pyproject.toml` and `paal/*` except the ASan-built `paal/_rt.cpython-315t-x86_64-linux-gnu.so`) keep the ASan extension strictly separate from `/work/git/paal/_rt*.so`.

### 2.2 Build System & `paal._rt` Runtime Integration

- **`setup.py`**: Replaced `_is_tsan_python()` with `_has_sanitizer(name)` (tokenizing comma-separated `-fsanitize=...` lists across `CFLAGS`/`BASECFLAGS`/`LDFLAGS`/`PY_CFLAGS`/`PY_LDFLAGS`). When `_ASAN` is True, automatically appends `['-fsanitize=address', '-fno-omit-frame-pointer']` to `extra_compile_args` and `['-fsanitize=address']` to `extra_link_args`.
- **`paal/_rt/codememory.cc`**: Under `_Py_ADDRESS_SANITIZER`, disables `PAAL_CODE_FORCED_WRITES` (`/proc/self/mem` pwrite), matching `_Py_THREAD_SANITIZER` and macOS so JIT code pages use the standard RW->RX `mprotect` path.
- **`paal/_rt/layout.{hh,cc}`, `paal/_rt/rt.cc`, `paal/_rt.pyi`**:
  - `get_build_info()['asan'] -> bool` reports whether `_rt` was compiled with `_Py_ADDRESS_SANITIZER`.
  - `get_asan_addrs() -> dict[str, int] | None` returns `None` on normal builds and resolves 6 ABI symbols via `dlsym(RTLD_DEFAULT, ...)` under `_Py_ADDRESS_SANITIZER`:
    - `load1`: `__asan_load1_noabort`
    - `loadN`: `__asan_loadN_noabort`
    - `store1`: `__asan_store1_noabort`
    - `storeN`: `__asan_storeN_noabort`
    - `poison`: `__asan_poison_memory_region`
    - `unpoison`: `__asan_unpoison_memory_region`
  - Zero new `H(...)` helpers were added to `paal/_rt/helpers.cc` (count remains **29 <= 30**).

### 2.3 `Arena` Redzoning & QSBR-Safe Shadow Poisoning

Under `_Py_ADDRESS_SANITIZER` (compiling to zero instructions on non-ASan builds):

- **`paal/_rt/arena.cc` & `paal/_rt/arena.hh`**:
  - `align_obj_size()` adds a >=16-byte right redzone after every arena object (`(sz + 16 + 15) & ~15`), preserving 16-byte alignment.
  - `asan_poison_slab_payload()` poisons the entire slab payload `[slab + 64, slab + 65536)` on fresh commit (`acquire_slab`), post-QSBR TLS ready/release (`push_tls_ready_or_release`), cage return (`return_slab_to_cage`), and global quarantine steal (`acquire_slab` step 2).
  - `init_arena_object()` calls `__asan_unpoison_memory_region(mem, basicsize)` with exact byte-level precision so trailing padding and the 16-byte right redzone stay poisoned.
  - `paal_asan_poison_obj_payload(self, tp)` poisons `[sizeof(PyObject), align_up(basicsize, 8))` immediately when an arena object is deallocated while leaving the 32-byte `PyObject_HEAD` unpoisoned until QSBR finishes. This catches immediate field use-after-free even while the slab is still alive, without false-positiving on free-threaded optimistic `_Py_TryIncrefCompare` / `ob_type` header reads before QSBR completion.
- **`paal/_rt/structs.cc`**: Calls `paal_asan_poison_obj_payload()` in `paal_struct_dealloc_pod`, `paal_struct_dealloc_nogc`, `paal_struct_dealloc_slow`, and `paal_rt_arena_clear_list`.
- **`paal/llpy/lib/containers.py`**: Gates `ll_arena_alloc_fast`'s inline bump-pointer path and `ll_close_sr_if_nofin`'s inline POD arena fast-dealloc path on compile-time `ASAN_ENABLED = bool(_rt.get_build_info()['asan'])`. Under ASan, JIT arena allocs delegate to `paal_arena_alloc_raw_slow` and POD deallocs fall through to `Py_DecRef` -> `paal_struct_dealloc_pod` so every JIT arena allocation and deallocation gets full redzoning and poisoning. On non-ASan builds, `llpy` folds the constant boolean away completely.

### 2.4 MIR ASan Instrumentation Pass (`paal/mir/asan.py`)

Wired into `paal/mir/backend.py:assemble(..., asan=...)` ahead of `instrument_tsan()` (complete no-op returning `fn` untouched on non-ASan builds):

- **Load / Store / `CasB` checks:**
  - 1-byte `Load` -> `__asan_load1_noabort(addr)`; 2/4/8-byte `Load` (plain and atomic, int and float) -> `__asan_loadN_noabort(addr, size)`.
  - 1-byte `Store` -> `__asan_store1_noabort(addr)`; 2/4/8-byte `Store` -> `__asan_storeN_noabort(addr, size)`.
  - `CasB` -> `__asan_store1_noabort(addr)` before the hardware CAS.
  - **Empirical ABI finding (unaligned granule-straddling overflows):** Testing both GCC 13 `libasan.so` and Clang 18 `libclang_rt.asan` showed that `__asan_load{4,8}` and `__asan_store{4,8}` only check the shadow byte at `p`, silently missing unaligned accesses that cross an 8-byte shadow granule boundary into a redzone (e.g., an 8-byte load at `malloc(10) + 4` or a 4-byte store at `malloc(10) + 7`). Using `__asan_loadN_noabort` / `__asan_storeN_noabort` catches every aligned and unaligned overflow cleanly, and the `_noabort` variants respect both `ASAN_OPTIONS=halt_on_error=1` (default immediate exit) and `halt_on_error=0` (report and continue).
- **Redzoned JIT stack `Alloc` frames:**
  - All positive-size start-block `Alloc` instructions are packed into a single buffer separated by 16-byte left, inter-slot, and right poisoned redzones.
  - **Empirical QBE stack alignment finding:** In `paal/qbe/amd64/emit.py` and `paal/qbe/arm64/emit.py`, an odd number of 4-byte `KW` spill slots makes QBE's `e.fn.slot` odd, leaving `O.alloc8` only 4-byte aligned rather than 8-byte aligned. To guarantee exact 8-byte ASan shadow granule alignment without ever poisoning an adjacent QBE spill slot, `instrument_asan` allocates `total_alloc + 8` and runtime-aligns `base = (raw + 7) & -8`, poisons `[base, base + total_alloc)`, defines each slot at `base + slot_off`, calls `__asan_unpoison_memory_region(slot_dst, slot_size)` (giving exact sub-granule right redzones even for non-8-multiple sizes such as `alloc8(4)`), and emits one `__asan_unpoison_memory_region(base, total_alloc)` before every `Ret`.
- **Clean-heap isolation (`paal/hir/runtime/compiling.py`):** `warm_compiler()` warms both `_asan_addrs()` and `_tsan_addrs()` on the clean thread so cached address dicts never allocate in `paal-scratch` mimalloc segments.
- **Cross-arch & performance properties:**
  - Works identically on `amd64` and `arm64`, leaves QBE's private spill slots uninstrumented, and preserves `via_text=False == via_text=True` byte-for-byte.
  - **Compile-time overhead:** Across all **352** registered `llpy` stubs on `amd64`, QBE + ASM assembly time goes from `8.29s` (`344,845 B`) to `12.07s` (`735,718 B`) — **1.46x** compile time and **2.13x** code size (linear, zero algorithmic blowup).

### 2.5 Persistent Vault (`paal/hir/vault`) Integration & Bug Fixed

Running `paal/tests/test_clean.py[vault]` under live ASan uncovered a real ASan incompatibility in `paal/hir/vault/reloc.py`:

- **Bug found & fixed (`_read_proc_maps()` vs ASan shadow VMAs):** `_audit_surviving_constants()` reads `/proc/self/maps` to reject leaked Process-1 pointers. Under ASan on x86_64 Linux, `/proc/self/maps` includes a 256 MB LowShadow (`7fff7000-8fff7000 rw-p`, containing `1 << 31`), a 2 TB `PROT_NONE` ShadowGap (`8fff7000-2008fff7000 ---p`, containing `0xffffffff` and `1 << 32`), and a 14 TB HighShadow (`2008fff7000-10007fff8000 rw-p`, containing `1 << 40`). `_read_proc_maps()` previously included `---p` guard pages and ASan shadow VMAs, misclassifying process-independent masks like `0xffffffff` as `leaked_process_address` and blocking all Vault saves.
- **Fix:** `_read_proc_maps()` now skips `PROT_NONE` (`---`) guard mappings on all builds and excludes ASan's LowShadow (via `__asan_get_shadow_mapping`, queried once at module import time on the clean heap) and multi-TB anonymous HighShadow VMAs while continuing to audit all real code, heap, mimalloc, and arena mappings.
- **Relocatable ASan instrumentation:** `_rewrite_mir_with_patch_table()` runs `instrument_asan(fn)` when `asan_addrs()` is active, `_build_runtime_addr_map()` maps the 6 ASan helper symbols to `RuntimeAddrSlot('asan:<key>')`, and `paal/hir/vault/loader.py:_resolve_runtime_addr()` resolves them via `asan_addrs()`. Every Vault-compiled HIR body, frameless/unboxed entry, entry stub, and `llpy` stub is therefore ASan-instrumented and 100% cross-process relocatable across ASLR (with a separate epoch automatically guaranteed by hashing `_rt.so`).

---

## 3. Building & Running Under ASan

To rebuild the isolated ASan `_rt` extension without touching `/work/git/paal/_rt*.so` (capped at 8 jobs):

```bash
PAAL_BUILD_JOBS=8 /work/git/.venv-asan/bin/python setup.py build_ext \
  --build-lib /tmp/paal-asan-build/lib \
  --build-temp /tmp/paal-asan-build/temp
cp /tmp/paal-asan-build/lib/paal/_rt*.so /tmp/paal-asan-run/paal/
```

To run pytest under ASan (run from `/tmp/paal-asan-run` so pytest imports the ASan `_rt` binary, and set `log_path` so xdist output capture cannot hide any ASan reports):

```bash
cd /tmp/paal-asan-run
rm -f /tmp/asan_report*
ASAN_OPTIONS="detect_leaks=0:log_path=/tmp/asan_report" \
  /work/git/.venv-asan/bin/python -m pytest -n 4 \
  paal/mir/tests/test_asan.py paal/tests/test_asan.py
ls -la /tmp/asan_report* 2>/dev/null || echo "ZERO ASAN REPORTS"
```

Verify `_rt.get_build_info()['asan']` is `True` before trusting an ASan run. Note that `paal/testing.py` automatically scales default wait timeouts (`wait_compiled`, `wait_jit_idle`, `settle_jit`, `drive_to_optimized`) by `4.0x` on ASan/TSan builds (`1.0x` on normal builds; explicit `timeout=...` callers unchanged) to accommodate sanitizer interpreter and compile-queue slowdown.

---

## 4. Tests & Verification

### Permanent Test Coverage Added
- **`paal/mir/tests/test_asan.py`**:
  - Cross-arch (`amd64` + `arm64`, `fast=False/True`, `via_text=False == via_text=True`) tests for `instrument_asan` covering 1/2/4/8-byte plain and atomic int/float loads and stores, `CasB`, packed redzoned multi-`Alloc` frames, multi-`Ret` unpoisoning, and zero-`Alloc` functions.
  - Non-ASan no-op verification (`instrument_asan(fn) is fn` and `assemble(fn, tsan=False) == assemble(fn, asan=False, tsan=False)`).
  - Live ASan proof-of-life subprocess suite verifying 9 intentional bugs exit with `rc == 66` and the exact expected ASan report (`heap_oob_read` unaligned 8B straddle, `heap_oob_write` unaligned 4B straddle, `heap_uaf`, `casb_oob`, `stack_oob_right` sub-granule byte `+4` on `alloc8(4)`, `stack_oob_left` byte `-1`, `arena_oob`, `arena_uaf_immediate`, `arena_uaf_post_qsbr`), verifying `ASAN_OPTIONS=halt_on_error=0` reports and continues, and verifying valid heap + stack + atomic + `CasB` + `Arena` execution passes with 0 reports.
- **`paal/tests/test_asan.py`**:
  - 7 end-to-end tests running on both regular and ASan builds: `get_build_info()['asan']` + `CodeMemory` RW->RX fallback; HIR Tier-1/Tier-2, splicing, frameless, `DictLookupTuple2`, `CallLruCache`, `BisectInt`, `DepSet` invalidation, and deopts; `Arena` + `inline=True` structs + `dc.Soa[T]` + weakrefs + cross-thread escape + QSBR reclaim; containers + `array.array` + `bytearray` under 4-thread stress; generators, `yield from`, async coroutines, `hookless=True`, and `rote`; deep recursive JIT stack frame unpoisoning across normal returns and exception unwinds; and cross-process Vault relocatable save + ASLR reload roundtrip.

### Verification Results (All Parallelism Capped at <= 8 vcores)
- **Lint & Types (`fixdocstrings -j 8`, `flake8 -j 8`, `RAYON_NUM_THREADS=8 ruff check paal`, `mypy paal`):** **0 issues** across 758 source files.
- **C++20 `-Wall -Wextra -Werror` Syntax Checks (`g++` and `clang++`):** Linux normal, Linux `-fsanitize=address`, Darwin `-U__linux__` normal, and Darwin `-U__linux__ -fsanitize=address` across all `paal/_rt/*.cc` — **all 6 configurations passed**.
- **Invariants:** `paal/_rt/helpers.cc` `H(...)` count = **29** (<= 30); main `/work/git/paal/_rt*.so` confirmed clean non-sanitizer (`asan=False`, `tsan=False`); `test_independence.py` + `test_lazy_imports.py` — **18 passed**.
- **Non-ASan Verification Matrix (`-n 8`):**
  - `--skip-backends -n 8 paal`: **2,198 passed, 5 skipped, 1 xfailed, 214 subtests passed** (0 failures).
  - `-n 8 paal/mir/tests`: **18 passed, 2 skipped**.
  - `--hir-refs 8 -n 8 paal/hir/tests/test_escape.py paal/utils/tests/test_arena.py paal/tests/test_asan.py paal/mir/tests/test_asan.py`: **46 passed, 1 skipped**.
  - `--hookless -n 8 paal/tests/{asan,tsan,lifecycle}.py`: **19 passed**.
- **Live ASan Verification (`ASAN_OPTIONS="detect_leaks=0:log_path=..."`, ZERO ASan reports across all runs):**
  - `paal/mir/tests/test_asan.py` + `paal/tests/test_asan.py` (including all 9 proof-of-life bug catches, `halt_on_error=0` continuation, valid ops, and Vault cross-process ASLR roundtrip): **11 passed, 0 ASan reports**.
  - `paal/tests/test_clean.py -k vault`: **1 passed, 0 ASan reports, 0 scratch leaks, 0 freelist hits**.
  - `paal/llpy/tests/test_llpy.py` (all 15 runtime tests): **15 passed, 0 ASan reports**.
  - `--hookless` (`paal/tests/{asan,tsan,lifecycle}.py`): **18 passed, 0 ASan reports**.
  - `paal/hir/tests/test_hookless.py`, `paal/hir/vault/tests/{test_unit,test_soundness}.py` (including `test_two_process_bit_identical_text` and `test_arm64_relocatable_compile_and_patch`), `paal/rote/tests/test_data_threads.py`, and `paal/hir/tests/test_generators.py`: **0 ASan reports** (only tests exceeding fixed subprocess/pytest wall-clock timeouts under ~5x ASan interpreter overhead timed out, with zero memory errors).
  - Broad 18-suite live ASan sweep (`-n 8`, covering `mir`, `arena`, `clean`, `code_arena`, `lifecycle`, `escape`, `refcounts`, `deps`, `soa`, `m11_lockfree_and_pure`, `records`, `stores`, `arrays`, `generators`, `rote`, `tsan`, `asan`): **253 passed, 0 ASan reports** (followed by fixing the 1 vault bug and scaling default sanitizer timeouts so `test_clean[vault]`, `test_data_threads`, and `test_coroutines_match_the_interpreter` all pass).
