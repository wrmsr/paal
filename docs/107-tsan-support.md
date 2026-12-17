# 107 - ThreadSanitizer (TSan) Support for Free-Threaded PAAL

> **Status:** Implemented and verified end-to-end across CPython 3.15.2t, `paal._rt`, and all JIT-emitted machine code (HIR, `llpy`, `entries`, and `rote`). Zero runtime overhead on normal non-TSan builds.

## 1. Goal & Scope

PAAL targets free-threaded CPython 3.15.2t exclusively, where multiple Python threads execute JIT-compiled machine code concurrently alongside background compile threads (`paal-jit` / `paal-scratch`) and lock-free CPython runtime data structures (lists, dicts, inline values, type/dict/function watchers, QSBR, adaptive bytecode, and per-code runtime state).

Without JIT-level instrumentation, ThreadSanitizer can observe CPython and `paal._rt` C++ code, but **cannot see any memory access or atomic synchronization performed by JIT-generated machine code**. Adding full TSan support therefore requires three layers working together:

1. A TSan-instrumented free-threaded CPython 3.15.2t interpreter (`--disable-gil --with-thread-sanitizer --with-assertions`).
2. A TSan-instrumented `paal._rt` C++ extension exposing the host process's `libtsan` ABI symbols.
3. A MIR instrumentation pass (`paal/mir/tsan.py`) that rewrites every JIT-compiled function before QBE emission to emit `__tsan_*` entry/exit, plain read/write, atomic load/store, and atomic CAS calls.

Stack-trace symbolization of JIT frames via custom weak sanitizer hooks was intentionally deferred; TSan reports the exact failing JIT PC alongside full C/CPython caller frames (sufficient to pinpoint races with disassembly). Makefile targets and DX wrapper scripts were also intentionally deferred until the core machinery is proven.

---

## 2. Architecture

### 2.1 TSan CPython 3.15.2t Build & Container ASLR Handling

CPython 3.15.2t is built from `ref/cpython` with:

```bash
./configure --prefix="$HOME/.pyenv/versions/3.15.2t-tsan" \
  --disable-gil --with-thread-sanitizer --with-assertions
```

`--with-pydebug` is intentionally omitted because `Py_REF_DEBUG` conflicts with PAAL's inline refcounting assumptions.

**Linux 6.12+ / container ASLR note:** Under containers where `seccomp` blocks `personality(ADDR_NO_RANDOMIZE)` and the kernel uses high-entropy mmap ASLR, Clang's `libtsan` (or PIE binaries) can hit `FATAL: ThreadSanitizer: unexpected memory mapping` on startup when mapped libraries collide with TSan's shadow ranges. Building with GCC 14 (`libtsan2`) and `-no-pie` plus a small C launcher wrapper (`execv` retry on TSan startup mapping collision, installed at `~/.pyenv/versions/3.15.2t-tsan/bin/python3.15t` -> `python3.15t-real`) starts reliably without modifying container security boundaries.

A separate venv (`/work/git/.venv-tsan`) and isolated overlay directory (`/tmp/paal-tsan-run`, symlinking `pyproject.toml` and `paal/*` except the TSan-built `paal/_rt.cpython-315t-x86_64-linux-gnu.so`) keep the TSan extension completely separate from the normal `/work/git/paal/_rt*.so`.

### 2.2 Build System & `paal._rt` Runtime Integration

- **`setup.py`**: Auto-detects `-fsanitize=thread` from `sysconfig` (`CFLAGS` / `LDFLAGS` / `CONFIGURE_CFLAGS`) and appends `-fsanitize=thread` to both compile and link args automatically when building under a TSan Python.
- **`paal/_rt/codememory.cc`**: Under `_Py_THREAD_SANITIZER`, disables the `/proc/self/mem` JIT code-writing path (writes use the standard RW->RX `mprotect` path so `libtsan` tracks code pages cleanly).
- **`paal/_rt/calls.cc`**: Under `_Py_THREAD_SANITIZER`, avoids `std::atomic_thread_fence(std::memory_order_acquire)` (which `libtsan` flags as unsupported), using `_Py_atomic_load_uint32` instead.
- **`paal/_rt/rt.cc` & `paal/_rt.pyi`**:
  - `get_build_info()['tsan'] -> bool` reports whether `_rt` was compiled with `_Py_THREAD_SANITIZER`.
  - `get_tsan_addrs() -> dict[str, int] | None` resolves 25 `__tsan_*` ABI symbols via `dlsym(RTLD_DEFAULT, ...)` (`__tsan_func_entry`, `__tsan_func_exit`, `__tsan_read{1,2,4,8}`, `__tsan_unaligned_read{2,4,8}`, `__tsan_write{1,2,4,8}`, `__tsan_unaligned_write{2,4,8}`, `__tsan_atomic{8,16,32,64}_{load,store}`, `__tsan_atomic8_compare_exchange_val`), returning `None` on non-TSan builds.
  - Zero new `H(...)` helpers were added to `paal/_rt/helpers.cc` (count remains **29 <= 30**).

### 2.3 QBE `O.retaddr` & MIR TSan Instrumentation Pass

- **QBE `O.retaddr`** (`paal/qbe/{ops.py,build.py,{amd64,arm64}/*}`, `paal/mir/{nodes.py,builder.py,peephole.py,render.py}`):
  - New `RetAddr` MIR node / `retaddr` QBE instruction returning the caller return address (`[rbp+8]` on `amd64`, `[x29+8]` on `arm64`) so `__tsan_func_entry(retaddr)` records real JIT stack frames on both architectures.
- **MIR pass (`paal/mir/tsan.py`, wired in `paal/mir/backend.py`)**:
  - Runs automatically in `assemble()` when `tsan_addrs() is not None`; complete no-op (`return fn`) on non-TSan builds (`assemble(fn) == assemble(fn, tsan=False)` byte-for-byte).
  - Keeps start-block `Alloc` instructions ahead of `__tsan_func_entry(retaddr)` and inserts `__tsan_func_exit()` before every `Ret`.
  - Plain `Load` / `Store`: inserts `__tsan_read1` / `__tsan_unaligned_read{2,4,8}` and `write` counterparts immediately before the access.
  - Atomic `Load` / `Store` (`op in ('ldarl', 'stlrl', 'stlrb')` or `atomic in ('relaxed', 'acquire', 'release')`): replaces the access with `__tsan_atomic{8,16,32,64}_{load,store}(addr, [val,] mo)` (handling sign/zero extensions and float `cast` conversions).
  - `CasB`: replaces with `__tsan_atomic8_compare_exchange_val(addr, exp_s8, des_s8, seq_cst, acquire)` + `extub` + `ceqw`, preserving `PyMutex` and `gi_frame_state` happens-before edges.
  - Because instrumentation operates on MIR before QBE, it:
    - Works identically on `amd64` and `arm64`.
    - Leaves QBE's thread-private spill slots uninstrumented.
    - Preserves `via_text=False == via_text=True`.
    - Adds only **1.30x** QBE compile-time overhead across all 330 registered `llpy` stubs (`7.04s` -> `9.11s` on non-TSan Python; linear, zero algorithmic blowup).

### 2.4 Atomic Annotation Discipline

`Load` and `Store` gained an optional `atomic` attribute (`'relaxed' | 'acquire'` for `Load`, `'relaxed' | 'release'` for `Store`), and `llpy` gained `atomic_{load,store}_{u8,u32,u64,i64,ptr}_relaxed` plus `Field(..., atomic=...)` on `CStruct` layouts. On non-TSan builds, `atomic='relaxed'` lowers to the exact same plain load/store instruction with zero overhead; under TSan, it lowers to `__tsan_atomic*_load`/`store` so TSan recognizes intentional lock-free CPython atomics without suppressing real races.

---

## 3. Real Bugs Found and Fixed by TSan

Running multithreaded JIT workloads and pytest suites under TSan immediately uncovered **eight distinct classes of real concurrency and memory-ordering bugs**:

1. **22-site double-`OB_MUTEX_OFF` bug in `paal/llpy/lib/{mappings,seqs}.py` *(Critical)***
   - `mutex_trylock(obj)` and `mutex_unlock(obj)` add `ob_mutex_offset` (10 bytes) automatically inside `paal/llpy/compiler.py`, yet 14 call sites in `mappings.py` and 8 in `seqs.py` passed `obj + OB_MUTEX_OFF`.
   - Those 22 sites were executing `lock cmpxchg` / `casb` at `obj + 20` (**byte 4 of `ob_ref_shared`!**) instead of `obj + 10` (`ob_mutex`), failing to mutually exclude concurrent CPython mutations and silently corrupting shared refcount bits under contention.
   - **Fix:** Fixed all 22 call sites (`57d699b`), added a compile-time `ast.BinOp` check in `paal/llpy/compiler.py` rejecting `mutex_trylock(x + ...)` / `mutex_unlock(x + ...)`, and added a unit regression test in `paal/llpy/tests/test_llpy.py`.

2. **Unsynchronized `PyFunction_AddWatcher` / `PyType_AddWatcher` from `paal-jit` (`paal/_rt/watches.cc`) *(Critical / Crash-Capable)***
   - CPython 3.15t writes `interp->func_watchers[i]` + `interp->active_func_watchers` (`Objects/funcobject.c:88-89`) and `interp->type_watchers[i]` (`Objects/typeobject.c:1097`) non-atomically without a lock; `notify_func_watchers` reads them lock-free and asserts `cb != NULL`.
   - Calling `PyFunction_AddWatcher` / `PyType_AddWatcher` lazily from the background `paal-jit` thread raced with `PyFunction_New` / `func_dealloc` / `PyType_Modified` on running user threads (and could crash with `cb == NULL` under weak ordering on ARM64).
   - **Fix:** Wrapped one-time `PyType_AddWatcher` and `PyFunction_AddWatcher` registration in `_PyEval_StopTheWorld(interp)` / `_PyEval_StartTheWorld(interp)` (pre-checking free slots so no Python error can be raised under STW), and published `paal_{global,type,func}_watch` and watcher IDs with release/acquire atomics (`b386afd`).

3. **Missing ARM64 acquire loads (`ldarl` / `atomic_load_ptr_acquire`) across HIR, `llpy`, and `rote` *(Real ARM64 Memory-Ordering Bugs)***
   - **Lock-free list reads (`paal/hir/lowering/loops.py`, `paal/rote/uops/subscr.py`, `paal/rote/lowering.py`):** Plain loads of `ob_item` and `ob_item[idx]` lacked acquire ordering against `py_list_resize`'s `_Py_atomic_store_ptr_release` — TSan directly reported data races against `list_allocate_array` (`allocated` header) and `memcpy` in `py_list_resize`!
   - **Lock-free attribute/dict/dep reads (`paal/hir/lowering/mirlowering.py`, `paal/rote/uops/attr.py`):** Plain loads of `LoadField` inline/slot values, `dict->ma_keys`, `managed_dict`, and `deps` / watched-global cells lacked acquire ordering against concurrent release stores.
   - **Code-state fast entry & code metadata loads (`paal/hir/lowering/{entries,calls,frameless,loops,mirlowering}.py`, `paal/llpy/lib/{builtins,calls,runtime}.py`):** Plain loads of `fast_direct_entry`, `fast_gen_entry`, `fast_frameless_entry`, `co_extra`, `co_monitoring`, and `co_tlbc` lacked acquire ordering against `paal_cs_refresh_fast` and CPython's release stores.
   - **Fix:** Upgraded all of these to `op='ldarl'` / `atomic_load_ptr_acquire` (`b386afd`).

4. **Non-atomic `code_state->run_under_monitoring` (`paal/_rt/{rt,codestate,calls,eval}.cc`)**
   - `paal_rt_attach_code` (`rt.cc:1057`) wrote `code_state->run_under_monitoring` non-atomically during tier-up while executing threads read it lock-free in `paal_try_direct_call_ready`, `calls.cc`, and `eval.cc`.
   - **Fix:** Switched all reads/writes to `_Py_atomic_{load,store}_int_relaxed` (`b386afd`).

5. **`paal_rt_local_monitors_active` & `code->_co_monitoring` race (`paal/_rt/{eval.hh,eval.cc}`)**
   - `paal_rt_monitoring_active*` read `code->_co_monitoring` non-atomically and `paal_rt_local_monitors_active` scanned `m->local_monitors.tools` without locking `code`, racing with CPython's `update_instrumentation_data` (`ASSERT_WORLD_STOPPED_OR_LOCKED(code)`).
   - **Fix:** Acquire-load `code->_co_monitoring` (`_Py_atomic_load_ptr_acquire`), take `Py_BEGIN_CRITICAL_SECTION(code)` on the cold `m != nullptr` path inside `paal_rt_local_monitors_active`, and evaluate `monitored` before taking `RuntimeLockGuard` in `paal_eval_frame_locked` (`b386afd`).

6. **Unsynchronized thread-list walk in `paal_rt_compute_st_head` (`paal/_rt/codestate.cc`)**
   - Walked `interp->threads.head` without `PyMutex_Lock(&interp->runtime->interpreters.mutex)` and did not re-check live thread count when clearing `paal_rt_set_workers_busy(False)`.
   - **Fix:** Hold `interpreters.mutex` during the thread-list walk and re-check thread count under lock (`57d699b`).

7. **TLBC inline-cache counter & `_PyCode_GetCode` races (`paal/_rt/{layout.hh,layout.cc,rt.cc}`, `paal/bytecode/codeattrs.py`, `paal/compiler.py`)**
   - `paal_rt_get_bytecode_copies` copied other threads' mutable non-atomic TLBC inline-cache counters (`ADVANCE_ADAPTIVE_COUNTER` in `Python/ceval_macros.h:359`).
   - Accessing `code.co_code` (including via `dis.get_instructions` in `paal/compiler.py:format_instructions`) triggers a CPython 3.15.2t non-atomic `memcpy` race in `_PyCode_GetCode` (`Objects/codeobject.c:2233`).
   - **Fix:** Added `paal_copy_opcodes_atomic` (reading only 1-byte atomic instruction-head opcodes and zeroing cache slots by default, with `include_caches=True` only for single-threaded `rote` attr tests) and `_rt.get_code_bytes` + `codeattrs.{code_bytes,code_instructions}` (`57d699b`, `b386afd`).

8. **Tier-1 profiling probe words, lock-free site caches, and `rote` counters**
   - Upgraded `RawWords.{read,write}_u64` (`paal/_rt/words.{hh,cc}`), `_rt.atomic_{read,write}_u64`, `paal/hir/profiling/{emitting,kinds/branches,kinds/executions}.py`, `paal/hir/vault/{loader,profiles}.py`, `paal/llpy/lib/{calls,runtime,typechecks}.py` (`paal_getattr_site`, `paal_new_tuple_record`, `isinstance`/ABC direct-mapped caches), `paal/llpy/layouts.py` (CPython relaxed fields: `ob_size`, `ma_used`, `dk_version`, `valid`, `used`, `tp_version_tag`, `hash`, `vectorcall`, `gi_frame_state`), and `paal/rote/stubs.py` (`tier_up_at`, `native_calls`, `exits`, `patience`, `asks`) to relaxed/acquire-release atomics (`b386afd`).

---

## 4. Upstream CPython 3.15.2t TSan Races Observed (Not PAAL Bugs)

The following races occur entirely inside CPython 3.15.2t itself when stressed under TSan:

1. **`Objects/codeobject.c:2233` (`_PyCode_GetCode`):** Redundant non-atomic `memcpy` of `co_code_adaptive` before `deopt_code()`. Avoided throughout PAAL via `_rt.get_code_bytes` / `codeattrs.code_instructions`.
2. **`Python/ceval.c:2416` (`_PyEval_UnpackIterableStackRef`):** Calls non-atomic `Py_SIZE(v)` on a `list` while formatting a `ValueError` during concurrent list resize (triggered by `paal/rote/tests/test_data_threads.py`).
3. **`Python/instrumentation.c:2420` (`monitoring_get_local_events_impl` vs `update_instrumentation_data:1728`):** Unsynchronized read of `local_monitors.tools` in `sys.monitoring.get_local_events()`.
4. **`Modules/arraymodule.c:558,571`:** CPython does not synchronize concurrent unsynchronized `array.array` element reads and writes across threads.

---

## 5. Building & Running Under TSan

To rebuild the isolated TSan `_rt` extension without touching `/work/git/paal/_rt*.so`:

```bash
/work/git/.venv-tsan/bin/python setup.py build_ext \
  --build-lib /tmp/paal-tsan-build/lib \
  --build-temp /tmp/paal-tsan-build/temp
cp /tmp/paal-tsan-build/lib/paal/_rt*.so /tmp/paal-tsan-run/paal/
```

To run pytest under TSan (run from `/tmp/paal-tsan-run` so pytest's `sys.path[0]` imports the TSan `_rt` binary, and use `TSAN_OPTIONS="log_path=..."` so xdist output capture cannot hide any warnings):

```bash
cd /tmp/paal-tsan-run
rm -f /tmp/tsan_report*
TSAN_OPTIONS="log_path=/tmp/tsan_report" \
  /work/git/.venv-tsan/bin/python -m pytest -n 4 \
  paal/mir/tests/test_tsan.py paal/tests/test_tsan.py
ls -la /tmp/tsan_report*  # should not exist (0 warnings)
```

Verify `_rt.get_build_info()['tsan']` is `True` before trusting a TSan run; note that pure-Python compiler execution runs ~15x slower under TSan-instrumented CPython, so tests using `threshold=1` with short timeouts can queue compiler/pytest internals ahead of target functions.

---

## 6. Tests & Verification

### Permanent Test Coverage Added
- **`paal/mir/tests/test_tsan.py`**:
  - Cross-arch (`amd64` + `arm64`, `fast=False/True`, `via_text=False == via_text=True`) tests for `O.retaddr` and `instrument_tsan` covering plain 1/2/4/8-byte loads/stores (int & float), relaxed/acquire/release atomics, `CasB`, and multi-`Ret` exit instrumentation.
  - Non-TSan zero-overhead/no-op check (`assemble(fn) == assemble(fn, tsan=False)`).
  - TSan runtime proof-of-life subprocess suite verifying intentional JIT data races exit with `rc == 66` and `WARNING: ThreadSanitizer: data race`, while `CasB` spinlock + `stlrb` and `stlrl`/`ldarl` handoff exit cleanly (`rc == 0`, 0 warnings).
- **`paal/llpy/tests/test_llpy.py::test_mutex_ops_reject_binop_and_use_single_offset`**:
  - Regression test for the compile-time `ast.BinOp` guard on `mutex_trylock`/`mutex_unlock` and single `ob_mutex_offset` lowering.
- **`paal/tests/test_tsan.py`**:
  - 7 tests running on both non-TSan and TSan builds: atomic `get_code_bytes` under concurrent execution, concurrent Tier-1 profiling + Tier-2 tier-up + polymorphic deopts, concurrent shared `dict`/`frozendict`/`tuple2`/`list` ops + mutations, concurrent `set`/`bytearray`/`functools.cache`, concurrent inline/slot/managed attrs + global/type/func watchers, concurrent HIR generators / `hookless=True` / `rote`, and concurrent `isinstance`/ABC/`NamedTuple`/`dataclass` caches.

### Verification Results
- **Lint & Types (`make fix && make check`):** `flake8`, `ruff`, `mypy` across 703 source files — **0 issues**.
- **Darwin C++ Syntax Check:** `clang++` and `g++` (`-U__linux__ -std=c++20 -Wall -Wextra -Werror -fsyntax-only` across all `paal/_rt/*.cc`) — **passed**.
- **Invariants:** `paal/_rt/helpers.cc` `H(...)` count = **29** (<= 30); `test_independence.py` + `test_lazy_imports.py` — **18 passed**.
- **Non-TSan Full Matrix (`-n 8`):**
  - `--skip-backends -n 8 paal`: **2,090 passed, 1 skipped, 1 xfailed, 214 subtests passed**.
  - `--hir-refs 8 -n 8 paal/hir/tests/{loops,attributes,stores,m11_lockfree_and_pure,profiling}.py`: **85 passed**.
  - `--hookless -n 8 paal/tests/{tsan,lifecycle,global_watch}.py`: **16 passed**.
  - `-n 8 paal/qbe/tests paal/mir/tests`: **1,648 passed, 162 skipped**.
- **TSan Verification (`-n 4`, `TSAN_OPTIONS="log_path=..."`):**
  - `paal/mir/tests/test_tsan.py`, `paal/tests/test_tsan.py`, and `paal/llpy/tests/test_llpy.py` (`tsan or mutex_ops_reject or inline_atomics`): **13 passed in 315s, 0 TSan warnings** (including `test_tsan_runtime_proof_of_life` catching an intentional JIT data race with `rc == 66` and accepting synchronized `CasB`/`stlrb` and `stlrl`/`ldarl` machine code).
  - Full `paal/mir/tests` + `paal/llpy/tests/test_llpy.py` (excluding the 330-stub cross-arch text sweep which exceeds pytest's 600s timeout under 15x TSan interpreter overhead): **all passed, 0 TSan warnings**.
  - `paal/hir/tests/test_deps.py` (concurrent global/type/func watcher tests): **0 TSan warnings**.
  - `paal/tests/test_noted_types.py`: **0 TSan warnings**.
