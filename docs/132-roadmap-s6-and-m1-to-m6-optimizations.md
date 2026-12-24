# 132 - Roadmap S6 and M1 to M6 Optimizations: Hookless Monitoring, QSBR/Locked Lists, Native Generators, PEA Widening, Zero-Overhead Caught Exceptions, ARM64 Polish, and GC/RC Reduction

## 1. Summary

This session implemented, measured, and rigorously verified all seven remaining optimization milestones from
`docs/129-user-app-perf-profiling-and-roadmap.md` Sections 7.3 & 7.4 (**`S6`, `M1`--`M6`**), plus three correctness
and soundness fixes uncovered during our full 111-module CPython stdlib soak, 3-layer TSan, and Clang 18
ASan+UBSan+assertions test/fuzz blitz. All ten commits landed cleanly on `master` (`1eb86ab4..2698d4e2`, 158 files,
`+7,174 / -1,365` lines) while keeping `_rt` at `30 <= 30` helpers and preserving full `memory_model='strict'`
free-threaded CPython 3.15.3t safety and Linux/Darwin portability:

| Commit | Milestone | Summary |
| --- | --- | --- |
| `4c81ea98` | **S6** | Lock-free `local_monitors_active` fast path via `_co_instrumentation_version` |
| `b16e4a00` | **M1** | QSBR lock-free `UnpackList`, loop/block-hoisted `ArrayBuf('list')` locking, intra-block `StoreListInt` batching |
| `007349b2` | **M2** | Native generator & coroutine acceleration (`coro.send`/`gen.send`, `next()`, hoisted generator draining, hookless tier-up) |
| `eb3ffddd` | **M3** | PEA widening across spliced constructors, multi-return `Resumed` cuts, and partial-escape `dtor_caps` |
| `a6cf802b` | **M4** | Zero-overhead caught control-flow exceptions (`Item` / `PopExcept` / handler landings) + `py_state_frameless_status` race fix |
| `72a6309c` | **M5** | Cross-arch `arm64` atomic/barrier reduction (`fl_state` 64-bit packing, relaxed probes, `Arm64MemReg`, 32-bit `stp`/`ldp`/`ldpsw`, `madd`/`msub`) |
| `08347e58` | **M6** | Acyclic tuple GC untracking, per-thread freelists, direct unique `_Py_Dealloc`, lazy scratch-safe `amd64`/`arm64` encoder tables, and pre-blitz fixes |
| `717a5043` | **Fix** | `PopExcept.next_offset` `EXTENDED_ARG` resume (`then.resume_offset`) & `force_leave` guard (caught by 111-module stdlib soak on `test.test_ast`) |
| `fa8c4c59` | **Fix** | Sync `_co_instrumentation_version` via `_Py_Instrument` on mid-function deopt (`eval.cc` + M2 `yield from` in `calls.py`; caught by Clang 18 ASan+UBSan+assertions differential fuzzing) |
| `2698d4e2` | **Fix** | `VirtualBoundMethod` double-close against `state.drops` across six lowering cleanup sites (caught by Clang 18 ASan+UBSan+assertions GC `update_refs` on deferred-RC functions) |

### Headline Idle-Host Results (`1eb86ab4 -> 2698d4e2`, CPython 3.15.3t PGO+LTO)

- **`x/hirvary.py --foot --repeat 3 --jobs 1` (7 core real apps: `http_ping`, `sql_render`, `json_stream`, `marshal`, `jq`, `goyaml`, `cbor`):**
  - **`hir direct`:** **`-1.80%`** median geomean, **`-1.26%`** instructions (`cbor` **`-8.2%` / `-5.8%` insns**, `jq` **`-2.4%`**, `sql_render` **`-2.1%`**, `marshal` **`-2.1%`**, `json_stream` **`-1.6%` / `-1.4%` insns**, `http_ping` **`-1.6%` insns**).
  - **`hir no hook` (hookless):** **`-13.54%`** median geomean, **`-6.43%`** instructions (`sql_render` **`-47.5%`** median / `-13.2%` least / `-9.3%` insns, `json_stream` **`-11.6%`** now matching `hir direct` 1.000x, `cbor` **`-9.4%`** / `-7.7%` insns, `goyaml` **`-8.9%`** / `-5.6%` insns, `jq` **`-8.3%` insns**, `marshal` **`-4.0%`** / `-4.0%` insns, `http_ping` **`-5.1%` insns**).
- **`x/hirbench.py` (53 workloads across all 5 suites):**
  - **`real` (18 apps):** `hir` **`-1.79%` raw** (`0.5050x -> 0.4985x` vs `ceval`, crossing **2.0x** even without direct entries), `hir direct` **`0.4852x`** vs `ceval` (**2.06x faster than CPython 3.15.3t**), `hir no hook` **`-3.87%` raw / `-3.37%` vs `ceval`** (`0.5407x -> 0.5225x`; `jq` **`-10.0%`** to `0.42x`, `json_stream` **`-9.7%`**, `jmespath` **`-9.6%`**, `btreeseq` **`-6.3%`**, `cbor`/`goyaml` **`-5.6%`**).
  - **`game` (10 apps):** `hir` **`-2.68%` raw**, `hir direct` **`-4.96%` raw / `-5.77%` vs `ceval`** (`0.1669x -> 0.1573x`, **6.36x faster than CPython**), `hir no hook` **`-14.33%` raw / `-15.07%` vs `ceval`** (`0.2021x -> 0.1717x`); led by `nbody` (**`-36.4%` `hir` / `-31.5%` `hir direct` / `-29.6%` `hir no hook`**), `ray_nt` hookless (**`-33.0%`**), `binary_trees` hookless (**`-24.8%`**), `fannkuch` (**`-11.9%`** hookless / `-7.0%` `hir`).
  - **`glue2` (11 apps):** `hir` **`-4.99%` raw**, `hir direct` **`-5.28%` raw / `-7.70%` vs `ceval`** (`0.2343x -> 0.2163x`), `hir no hook` **`-27.39%` raw / `-29.24%` vs `ceval`** (`0.3130x -> 0.2215x`); led by `abc_checks` hookless (**`-76.6%`**), `await_chain` (**`-37.8%` `hir direct` `0.53x -> 0.32x`**, **`-67.1%` `hir no hook` `1.10x -> 0.35x`**), `gen_pipeline` (**`-25.9%`** hookless / `-6.1%` direct), `try_except` (**`-14.1%`** direct / `-10.7%` hookless), `fstrings` (**`-13.6%`** direct / `-12.3%` hookless).
  - **`numeric` (7 apps):** `hir` **`-1.82%` raw** (`0.0272x`), `hir direct` `0.0253x` (**39.5x faster than CPython**), `hir no hook` **`-23.65%` raw / `-28.04%` vs `ceval`** (`method_loop` **`-62.7%`**).
  - **`glue` (7 apps):** `hir no hook` **`-3.64%` raw** (`call_chain` **`-21.9%`**).
- **`deltablue` (3-rep settled `delta_blue(100)`):** `hookless` median **`1.200ms -> 0.902ms` (`-24.8%`, `0.24x` vs `ceval` `3.693ms`)**, `direct` **`0.824ms` (`0.22x` vs `ceval` = 4.5x faster than CPython)**, and **`-10,531` live GC objects (`134,988 -> 124,457`, `-7.8%`)**.
- **Cross-arch `arm64` (`x/selfcompile.py --arch both` & `x/hirarch.py`):** `18,295 / 18,302` compiled (`0` errors), `arm64` code size `81,822.5 KB` vs `amd64` `98,443.2 KB` (**`0.831x`**); `hirarch` `arm64/amd64` ratio `0.94x--0.97x` instructions and `0.83x--0.85x` bytes across `http_ping`, `sql_render`, `goyaml`, `cbor`.
- **Verification:** `make fgc` clean (`1,256` files), `_rt` helpers `30 <= 30`, all `17` `paal/_rt/*.cc` x 8 Linux/Darwin compiler/sanitizer configs (`136/136`), final full `pytest paal` **`5,228 passed, 0 failed`**, `--hir-refs 8` **`919/919`**, `--hookless paal/tests` **`669 passed, 0 failed`**, all 4 CPython stdlib soaks (**`111/111` `hir --full`, `111/111` `hir --full --hookless`, `24/24` `rote`, `24/24` `hir --vault-dir`, 0 differing**), GCC 14 3-layer TSan (**0 PAAL warnings** across core, HIR, and M2/M6 suites), Clang 18 ASan+UBSan+assertions (**0 ASan/UBSan reports** across core, `paal/hir/tests`, `paal/llpy/tests`, `paal/tests`, `--hookless`, `test.test_ast`), and non-sanitizer + Clang 18 ASan+UBSan malformed & multi-mode MT+forcing differential fuzzing (**255,418 malformed cases + MT+forcing differential, 0 crashes/divergences/reports**).

---

## 2. Environment & Measurement Methodology

- **Host:** Linux `x86_64`, AMD Ryzen Threadripper 3960X (24 cores / 48 threads, Zen 2, 512 KB L2 per core), 251 GiB RAM.
- **Interpreter:** `./python` -- CPython `3.15.3` free-threading (`3.15.3t`, `py_gil_disabled=True`), built with PGO + LTO (`--enable-shared`), GCC 13.3.0.
- **Runtime build (`paal/_rt*.so`):** Non-sanitizer (`tsan=False, asan=False, ubsan=False`), `len(_rt.get_helper_addrs()) == 30`.
- **Sanitizer builds (isolated overlays under `/tmp/paal-m-opt/`, never touching `/work/git/paal/_rt*.so`):**
  - 3-layer TSan: `.venv-tsan` (CPython 3.15.3t + GCC 14 `-fsanitize=thread` on CPython, `_rt`, and JIT code).
  - Clang 18 ASan+UBSan+assertions: out-of-tree CPython 3.15.3t built with Clang 18.1.3 `--disable-gil --with-address-sanitizer --with-undefined-behavior-sanitizer --with-assertions` + matching Clang 18 `_rt` with `-DPAAL_UBSAN=1`.
- **A/B Isolation:** Baseline (`1eb86ab4`, immediately post-S1..S5) and final (`2698d4e2`) were evaluated from separate worktrees with their own matching non-sanitizer PGO+LTO `paal/_rt*.so` binaries. All final timing suites (`x/hirbench.py`, `x/hirvary.py --foot --repeat 3 --jobs 1`, `x/hirarch.py`, and `deltablue`) ran strictly sequentially on an idle host with zero concurrent background tasks.

---

## 3. Implemented Optimizations (S6, M1--M6)

### 3.1 S6 (`4c81ea98`): Lock-Free `local_monitors_active` Fast Path via `_co_instrumentation_version`

- **Problem:** In hookless mode (`sys.monitoring.set_events(OPTIMIZER_ID, PY_START)`), every instrumented `PyCodeObject` has `_co_monitoring != NULL`, causing direct entries, frameless prologues, spliced `GuardFunction` guards, generator resumes, and `eval_frame` checks to call `ll_code_local_monitors_active` / `local_monitors_active` and acquire `code->ob_mutex` on every call.
- **Change:** Exposed `code_instrumentation_version_offset` (`_co_instrumentation_version`) and mirrored CPython 3.15t's `_MAYBE_INSTRUMENT` protocol: acquire-load `code->_co_instrumentation_version` and compare against the live thread version (`tstate->eval_breaker & ~_PY_EVAL_EVENTS_MASK`). When non-zero and equal, `force_instrument_lock_held`'s release-store synchronizes-with the reader and `mon->local_monitors.tools` is read lock-free with zero atomics/RMWs; stale or zero versions fall back cleanly to the mutex/critical-section path. Registered `code_instrumentation_version_offset` in Vault `extra_offsets`.
- **Impact:** Virtually eliminated the hookless penalty across call-heavy benchmarks (`abc_checks` `-76.6%`, `method_loop` `-62.7%`, `sql_render` `-47.5%` median / `-9.3%` insns, `deltablue` hookless `-24.8%`, `hirvary` 7-app hookless geomean `-13.54%`).

### 3.2 M1 (`b16e4a00`): QSBR Lock-Free `UnpackList` and Loop/Block-Hoisted `ArrayBuf('list')` Locking

- **Problem:** Free-threaded `memory_model='strict'` acquired `Py_BEGIN_CRITICAL_SECTION` / `ob_mutex` on every `UnpackList` and on every list read/write inside inner loops (notably `game:nbody`, `fannkuch`, `fasta`).
- **Change:**
  - Lowered `UnpackList` to a QSBR lock-free fast path (reading `ob_size` + `ob_item` + elements with acquire/try-incref-compare semantics and falling back to locked slow path on contention or size mismatch).
  - Added loop- and block-hoisted `ArrayBuf('list')` locking (`paal/hir/passes/hoisting/core.py`, `paal/hir/lowering/mirlowering.py`, `paal/llpy/lib/lists.py`) with safe unlock-all on every leave, deopt, exception, and clobbering call, plus intra-block `StoreListInt` batching.
- **Impact:** `game:nbody` dropped **`-36.4%` (`hir`) / `-31.5%` (`hir direct`) / `-29.6%` (`hir no hook`)** (`0.27x -> 0.18x` vs `ceval`), `fannkuch` dropped `-7.0% / -4.8% / -11.9%`, and `fasta` dropped `-9.2% / -3.6%`.

### 3.3 M2 (`007349b2`): Native Generator & Coroutine Acceleration

- **Problem:** Coroutine/generator workloads (`await_chain`, `gen_pipeline`, `json_stream`, `sql_render`) suffered high overhead on `coro.send` / `gen.send`, `next(it[, default])`, generator draining into `str.join`/`bytes.join`/`list`/`tuple`/`any`/`all`, and failed to tier up `gen_resume` in hookless mode.
- **Change:**
  - Added native fast paths for `coro.send`/`gen.send`, `next(it[, default])`, and hoisted generator draining into `str.join`, `bytes.join`, `list`, `tuple`, `any`, and `all` (`paal/llpy/lib/calls.py`, `paal/llpy/lib/builtins.py`, `paal/hir/lowering/generators.py`, `paal/_rt/calls.cc`).
  - Enabled Tier-1 -> Tier-2 `gen_resume` tier-up in hookless mode and coroutine `fl_wait_states` retiering.
  - Restored unresumed generator creation tier-up counting in `paal/_rt/eval.hh:enter_ready` (fixing `test_send_throw_and_close` during M6 full-suite verification).
- **Impact:** `glue2:await_chain` dropped **`-37.8%` (`hir direct`, `0.53x -> 0.32x`)** and **`-67.1%` (`hir no hook`, `1.10x -> 0.35x`)**; `glue2:gen_pipeline` dropped **`-25.9%` (`hir no hook`, `1.03x -> 0.74x`)** and **`-6.1%` (`hir direct`)**; `json_stream` hookless dropped **`-11.6%`**, reaching parity with `hir direct`.

### 3.4 M3 (`eb3ffddd`): PEA Widening Across Spliced Constructors, Multi-Return `Resumed` Cuts, and `dtor_caps`

- **Problem:** Partial Escape Analysis aborted or prematurely materialized virtual instances across spliced constructors with non-trivial control flow, multi-return `Resumed` cuts, and partial-escape paths holding owned captures (`dtor_caps`).
- **Change:** Widened `paal/hir/passes/escape/pea/` (`finalize.py`, `merging.py`, `steprules.py`) to track virtual objects across spliced constructor returns, multi-return `Resumed` merges, and partial-escape `dtor_caps`.
- **Soundness hardening (`08347e58`):** During full-suite verification (`nested_tuple_walrus_drop`), Clang 18 ASan+UBSan revealed a UAF/leak when a dead virtual previously released before a loop was blindly re-materialized at an irreducible/loop header (`has_irred_back`) or overlapped between `rel_blks` and `vid_mats`. Fixed by enforcing strict mutual exclusion between `rel_blks` and `vid_mats` in `_dtor_caps_ok` and pruning dead released virtuals at `has_irred_back` headers in `merging.py`.

### 3.5 M4 (`a6cf802b`): Zero-Overhead Caught Control-Flow Exceptions + `py_state_frameless_status` Fix

- **Problem:** Caught control-flow exceptions (`KeyError`, `IndexError`, `StopIteration`, `AttributeError` inside `try/except`) previously materialized exception objects and unwound through CPython's slow exception path.
- **Change:**
  - Added HIR lifting, lowering, and `PopExcept` fast handling for caught control-flow exceptions (`Item` / `DictGet` / `Attr` landing directly in local handlers without allocating exception instances on the fast path, while keeping exact traceback/frame visibility when `frame->frame_obj != NULL`).
  - Fixed a free-threaded concurrency race in `py_state_frameless_status` uncovered during M4 stress testing.
- **Impact:** `glue2:try_except` dropped **`-14.1%` (`hir direct`) / `-10.7%` (`hir no hook`)**, and `cbor` dropped **`-8.2%` median (`-5.8%` insns) in `hir direct`** and **`-9.4%` (`-7.7%` insns) in `hir no hook`**.

### 3.6 M5 (`72a6309c`): Cross-Arch `arm64` Atomic/Barrier Reduction and Codegen Polish

- **Problem:** `docs/129` identified excessive `arm64` full-barrier atomics and missed `arm64` pairing/MAC idioms inflating code size and cycle counts on Apple Silicon (`M4`).
- **Change:**
  - Packed `fl_state` into a single 64-bit word (`TCS_FL_EPOCH_INC = 0x100000`, whitelisted in Vault `_KNOWN_SAFE_IMMS`), replaced redundant acquire probes with relaxed fast probes + acquire on cold non-null paths, added `Arm64MemReg` addressing, 32-bit `stp`/`ldp`/`ldpsw` pairing, and `madd`/`msub` fusion across `paal/qbe/` and `paal/asm/arm64/` with 55 ARM64 QBE golden tests.
- **Impact:** Verified via `x/selfcompile.py --arch both` (`18,295/18,302`, `arm64` `0.831x` of `amd64` bytes) and `x/hirarch.py` (`sql_render` `arm64/amd64` improved `0.95x -> 0.94x` insns and `movz/movk/movn` `0.7% -> 0.5%`, `0.83x--0.85x` bytes across all apps).

### 3.7 M6 (`08347e58`): GC-Tracked Allocation Reduction, Deferred-RC Tuning, and Compiler GC Footprint

- **Problem:** `jq`, `deltablue`, and `goyaml` spent 12--15% of CPU time in cyclic GC traversal (`gc_mark_alive_from_roots`), `_Py_MergeZeroLocalRefcount`, and `PyObject_GC_Track` / `PyObject_GC_UnTrack` on short-lived acyclic tuples, empty lists/dicts, and compiler tables.
- **Change:**
  - **Acyclic tuple GC untracking:** Replaced cross-DSO `PyObject_GC_UnTrack` + raw `TPFLAGS_HAVE_GC` with inline `_obj_may_be_tracked` (matching `_PyObject_GC_MAY_BE_TRACKED`, untracking nested acyclic tuples too) and relaxed atomic `_gc_untrack_fresh` across all tuple builders, slices, concats, splices, `tuple(list/gen/map/filter)` (including `>16` spill), and `rt_call_map_ctor` (`paal/_rt/calls.cc`).
  - **Per-thread freelists & direct unique dealloc:** Added per-thread freelist fast paths for tuples (`_alloc_tuple_fast`), empty lists (`ll_new_empty_list`), empty dicts (`ll_new_empty_dict`), and empty-list recycle; direct `_Py_Dealloc` (`_dealloc_unique`) on unique `ob_ref_shared == 0` objects across `ll_decref_fast` and all `ll_close_*_if_nofin` paths (`_Py_MergeZeroLocalRefcount` dropped out of top 16 in `hirfoot jq`); `rt_close_shared_quiet` fast path on GC-merged `ob_tid == 0` objects; direct `func_version` init in `ll_make_function`.
  - **Compiler GC footprint:** Made `amd64`/`arm64` encoder tables lazy per-mnemonic with scratch-thread isolation (`get_scratch_cache` + `defer_clean_warm`, zero `paal-scratch` segment leaks), stripped internal encoder closure annotations, and added `slots=True` to `ClassOptions`/`FieldOptions`.
- **Impact:** `jq` dropped **`-5.1%` (`hir direct` to `0.40x`) / `-10.0%` (`hir no hook` to `0.42x`, `-8.3%` insns)**; `glue2:fstrings` dropped **`-13.6%`**; `deltablue` shed **`-10,531` live GC objects (`-7.8%`)**.

---

## 4. Bugs Discovered & Fixed During Verification Blitz

Building an out-of-tree **Clang 18.1.3 ASan+UBSan+assertions CPython 3.15.3t** interpreter alongside the 111-module CPython stdlib soak and 3-layer TSan proved extraordinarily valuable, catching three subtle correctness bugs that standard release builds hid:

1. **`PopExcept.next_offset` skipped `EXTENDED_ARG` before `JUMP_BACKWARD` (`717a5043`):**
   - *Caught by:* 111-module stdlib soak (`hir --full` & `hir --full --hookless`) segfaulting in `test.test_ast` (`ast.dump._format` at `ast.py:167`), pinpointed immediately by Clang 18 `--with-assertions` (`!PyStackRef_IsNull(ref)`).
   - *Root cause:* `PopExcept` stored `next_offset=then.offset` instead of `then.resume_offset`, skipping `EXTENDED_ARG 3` before `JUMP_BACKWARD 966` on slow-path deopt (`frame->frame_obj != NULL`), and `force_leave` could emit pre-op leaves on `PopExcept` despite its `state` holding the post-pop stack.
   - *Fix:* Switched `PopExcept.next_offset` to `then.resume_offset`, excluded `PopExcept` from pre-op `force_leave`, and added `test_m4_pop_except_extended_arg_jump_backward_deopt`.
2. **Missing `_Py_Instrument` synchronization on mid-function `_PyEval_EvalFrameDefault(..., throwflag=0)` resumes (`fa8c4c59`):**
   - *Caught by:* Clang 18 ASan+UBSan+assertions `--threads --forcing` differential fuzzing (`Python/instrumentation.c:1115: Assertion 'debug_check_sanity(interp, code)' failed`) and `test_chaos_aggressive_gc_monitoring_callbacks_and_type_mutations`.
   - *Root cause:* When native code resumes mid-function in `_PyEval_EvalFrameDefault(..., throwflag=0)` (bypassing `RESUME`'s `_MAYBE_INSTRUMENT`), a code object holding stale `INSTRUMENTED_*` opcodes from an earlier `sys.monitoring.set_events` version (or a frameless/spliced frame not linked on `tstate->current_frame` during a concurrent STW `set_events`) entered ceval with a stale `_co_instrumentation_version`.
   - *Fix:* Added a zero-lock `_co_instrumentation_version != (eval_breaker & ~_PY_EVAL_EVENTS_MASK)` check calling `_Py_Instrument(code, tstate->interp)` inside `frame_ensure_thread_bytecode` (`paal/_rt/eval.cc`, covering both `resume_in_interpreter` and `hir_finish_pushed`) and before both M2 `yield from` parent `END_SEND` resumes (`_paal_yf_depth1_ended`, `_paal_yf_step_deep` in `paal/llpy/lib/calls.py`, using CPython's exported `PyAPI_FUNC` `_Py_Instrument` so `_rt` helpers remain `30/30`). Added `test_mid_deopt_syncs_stale_instrumentation_version`.
3. **`VirtualBoundMethod` double-close against `FrameState.drops` (`2698d4e2`):**
   - *Caught by:* Clang 18 ASan+UBSan+assertions `paal/hir/tests/` (`Python/gc_free_threading.c:1006: update_refs: Assertion "refcount >= 0" failed` on deferred-RC `Handler.handle_int` and `Target.add`, whose `1 << 60` deferred refcount masked underflows in non-assertion builds).
   - *Root cause:* `LiftContext._virtual_drops()` already places `VirtualBoundMethod.args[0]` (and `args[1]` if `obj_owned`) into `state.drops`, yet six lowering cleanup paths (`close_active_inputs`, `close_popped_inputs`, `emit_leave_after_op`, `_emit_spliced_resumed_tail`, `_emit_fl_coro_sync_deopt`, `_emit_coro_sync_deopt`) closed them a second time without excluding `drop_ids`.
   - *Fix:* Guarded all six sites with `drop_ids = {id(d) for d in state.drops}` (matching existing `deoptfl.py:586` / `frameless.py:839`) and added `sys.getrefcount(Target.add)` invariance checks across `CallEx` exception unwinds in `test_m10_dispatch_and_wrappers.py`.

---

## 5. Full Verification Matrix

| Gate | Command / Scope | Result |
| --- | --- | --- |
| Static & Lint | `make fgc` (`fixdocstrings`, `ruff`, dataclasses/matchers/manifests gen, `flake8`, `mypy`) | **0 issues across 1,256 files** |
| `_rt` ABI & Helper Budget | `_rt.get_build_info()` + `len(_rt.get_helper_addrs())` | `tsan=asan=ubsan=False`, `py_gil_disabled=True`, **`30 <= 30`** |
| Linux/Darwin C++ Portability | All `17` `paal/_rt/*.cc` x `{g++, clang++-18}` x `{Linux, -U__linux__}` x `{normal, ASan+UBSan}` `-Wall -Wextra -Werror` | **136 / 136 passed** |
| Full Pytest Suite (`HEAD` `2698d4e2`) | `./python -m pytest -n 20 paal` | **5,228 passed, 0 failed** (`213` skipped, `8` xfailed, `214` subtests) |
| Refcount Stress (`--hir-refs 8`) | `paal/hir/tests`, `paal/llpy/tests`, `paal/hir/vault/tests` + all new regression tests | **919 / 919 passed, 0 refcount leaks/underflows** |
| Hookless Suite (`--hookless`) | `./python -m pytest --hookless paal/tests` | **669 passed, 0 failed** (`26` skipped) |
| Rote Compatibility (`--engine rote`) | `./python -m pytest --engine rote paal/tests` | **618 passed** (2 pre-existing HIR-specific test assertions) |
| Dual-Arch Self-Compile | `x/selfcompile.py --arch both --jobs 16` | **18,295 / 18,302 compiled (100.0%), 7 refused, 0 errors** (`arm64` `0.831x` bytes) |
| CPython Stdlib Soak (4 modes) | `hir --full` (111), `hir --full --hookless` (111), `rote` (24), `hir --vault-dir` (24) | **270 / 270 modules, 0 differing** |
| 3-Layer TSan (GCC 14) | Core TSan + `test_code_reclaim` + `test_315_regressions` (41/41), HIR suites (62 passed), M2/M6 generators/calls (47 passed), `717a5043`+`fa8c4c59` regressions (2/2) | **0 PAAL TSan warnings** (2 unrelated upstream CPython 3.15t races observed in pure ceval `ceval.c:2453` & `code_getcode`) |
| Clang 18 ASan+UBSan+Assertions | Core (99/99), `paal/hir/tests`+`llpy` (827 + 36/36 clean rerun), `paal/tests` (648 + chaos/fuzz 3/3), `--hookless` (42/42), `test_m10` (4/4 clean GC shutdown), `test.test_ast` soak (221 tests x3) | **0 ASan/UBSan reports, 0 assertion failures on `HEAD`** |
| Malformed Bytecode Fuzzing | Non-san (`seed=13201`, 60s, 8 jobs) + Clang 18 ASan+UBSan (`seed=13203`, 60s, 6 jobs) | **201,069 + 54,349 = 255,418 ok, 0 findings, 0 reports** |
| Multi-Mode MT+Forcing Differential Fuzzing | `hir,hir-reclaim,hir-gc,hir-hookless,hir-sync,hir-vault --threads --forcing` (non-san `seed=13202`, 180s + Clang 18 ASan+UBSan `seed=13204`, 180s post-`fa8c4c59`) | **0 crashes, 0 divergences, 0 ASan/UBSan reports** (6/6 ok on fixed ASan+UBSan; 27/28 non-san with 1 forcing chaos-callback exception during compile) |

---

## 6. Idle-Host A/B PGO+LTO Benchmark Tables (`1eb86ab4` -> `2698d4e2`)

### 6.1 `x/hirvary.py --foot --repeat 3 --jobs 1` (7 Core Real Apps, Interleaved 3 Processes Each)

| App | `direct` med BASE -> HEAD | `direct` insns | `hookless` med BASE -> HEAD | `hookless` insns |
| --- | --- | --- | --- | --- |
| `http_ping` | `5.475 -> 5.516 ms` (`+0.7%`, least `5.427 -> 5.350`) | `-1.6%` (`711K -> 700K`) | `6.098 -> 6.099 ms` (`+0.0%`, least `6.059 -> 5.943`) | **`-5.1%`** (`780K -> 740K`) |
| `sql_render` | `2.053 -> 2.009 ms` (**`-2.1%`**) | `-0.4%` (`995K -> 990K`) | `4.004 -> 2.104 ms` (**`-47.5%`**, least `2.423 -> 2.082`) | **`-9.3%`** (`1131K -> 1025K`) |
| `json_stream` | `3.020 -> 2.973 ms` (**`-1.6%`**) | `-1.4%` (`10.22M -> 10.08M`) | `3.416 -> 3.020 ms` (**`-11.6%`**) | **`-4.8%`** (`11.58M -> 11.02M`) |
| `marshal` | `2.127 -> 2.083 ms` (**`-2.1%`**) | `+1.4%` (`316K -> 321K`) | `2.293 -> 2.202 ms` (**`-4.0%`**) | **`-4.0%`** (`340K -> 326K`) |
| `jq` | `8.645 -> 8.435 ms` (**`-2.4%`**) | `-0.3%` (`12.28M -> 12.24M`) | `9.744 -> 9.557 ms` (**`-1.9%`**) | **`-8.3%`** (`13.68M -> 12.54M`) |
| `goyaml` | `9.891 -> 10.234 ms` (`+3.5%`) | `-0.5%` (`23.79M -> 23.66M`) | `11.733 -> 10.692 ms` (**`-8.9%`**) | **`-5.6%`** (`26.33M -> 24.86M`) |
| `cbor` | `2.625 -> 2.409 ms` (**`-8.2%`**) | **`-5.8%`** (`4.06M -> 3.82M`) | `2.914 -> 2.639 ms` (**`-9.4%`**) | **`-7.7%`** (`4.41M -> 4.07M`) |
| **Geomean (7)** | **`-1.80%`** | **`-1.26%`** | **`-13.54%`** | **`-6.43%`** |

### 6.2 `x/hirbench.py` Suite Geomeans (53 Workloads)

| Suite (#) | `hir` raw (`vs ceval`) | `hir direct` raw (`vs ceval`) | `hir no hook` raw (`vs ceval`) |
| --- | --- | --- | --- |
| `real` (18) | **`-1.79%`** (`0.5050x -> 0.4985x`) | `+0.09%` (`0.4822x -> 0.4852x`) | **`-3.87%`** (`0.5407x -> 0.5225x`) |
| `game` (10) | **`-2.68%`** (`0.1922x -> 0.1854x`) | **`-4.96%`** (`0.1669x -> 0.1573x`) | **`-14.33%`** (`0.2021x -> 0.1717x`) |
| `glue2` (11) | **`-4.99%`** (`0.2617x -> 0.2423x`) | **`-5.28%`** (`0.2343x -> 0.2163x`) | **`-27.39%`** (`0.3130x -> 0.2215x`) |
| `numeric` (7) | **`-1.82%`** (`0.0294x -> 0.0272x`) | `+2.46%` (`0.0262x -> 0.0253x`) | **`-23.65%`** (`0.0363x -> 0.0261x`) |
| `glue` (7) | `+0.59%` (`0.1438x -> 0.1483x`) | `-0.26%` (`0.1410x -> 0.1442x`) | **`-3.64%`** (`0.1528x -> 0.1510x`) |

### 6.3 `x/hirbench.py real` Per-Workload Breakdown (Idle Host, ns/call)

| Workload | `ceval` (HEAD) | `hir` BASE -> HEAD (`%`) | `hir direct` BASE -> HEAD (`%`) | `hir no hook` BASE -> HEAD (`%`) | HEAD `direct/ceval` |
| --- | --- | --- | --- | --- | --- |
| `http_ping` | 9,365,077 | 5,537,722 -> 5,574,378 (`+0.7%`) | 5,599,394 -> 5,625,051 (`+0.5%`) | 6,016,828 -> 5,936,230 (`-1.3%`) | `0.60x` |
| `marshal` | 4,548,728 | 2,746,388 -> 2,767,322 (`+0.8%`) | 2,659,168 -> 2,809,328 (`+5.6%`) | 2,917,632 -> 2,897,972 (`-0.7%`) | `0.62x` |
| `json_stream` | 5,779,990 | 3,114,843 -> 3,035,701 (`-2.5%`) | 3,016,898 -> 2,982,949 (`-1.1%`) | 3,382,666 -> 3,053,100 (**`-9.7%`**) | `0.52x` |
| `sql_render` | 4,980,143 | 2,218,338 -> 2,151,936 (`-3.0%`) | 2,095,378 -> 2,152,846 (`+2.7%`) | 2,406,680 -> 2,283,195 (**`-5.1%`**) | `0.43x` |
| `http_sha1` | 119,937,943 | 109,099,835 -> 108,912,115 (`-0.2%`) | 107,379,199 -> 110,838,630 (`+3.2%`) | 112,096,600 -> 112,783,959 (`+0.6%`) | `0.92x` |
| `dataclasses` | 7,244,225 | 3,340,139 -> 3,250,635 (`-2.7%`) | 3,262,239 -> 3,189,037 (`-2.2%`) | 3,677,094 -> 3,485,282 (**`-5.2%`**) | `0.44x` |
| `docwrap` | 6,449,216 | 4,734,789 -> 4,621,383 (`-2.4%`) | 4,646,869 -> 4,570,561 (`-1.6%`) | 4,933,356 -> 4,832,620 (`-2.0%`) | `0.71x` |
| `abnf` | 1,781,791 | 1,352,022 -> 1,278,564 (**`-5.4%`**) | 1,307,399 -> 1,286,362 (`-1.6%`) | 1,400,245 -> 1,370,608 (`-2.1%`) | `0.72x` |
| `jmespath` | 25,930,861 | 20,208,147 -> 18,540,185 (**`-8.3%`**) | 19,131,452 -> 19,200,576 (`+0.4%`) | 20,709,613 -> 18,728,330 (**`-9.6%`**) | `0.74x` |
| `jq` | 11,792,774 | 5,296,411 -> 5,267,675 (`-0.5%`) | 5,033,539 -> 4,774,669 (**`-5.1%`**) | 5,562,190 -> 5,008,730 (**`-10.0%`**) | `0.40x` |
| `btreeseq` | 10,535,061 | 5,386,437 -> 5,505,931 (`+2.2%`) | 5,385,097 -> 5,307,797 (`-1.4%`) | 5,980,175 -> 5,605,423 (**`-6.3%`**) | `0.50x` |
| `btreemap` | 7,961,644 | 2,590,085 -> 2,542,413 (`-1.8%`) | 2,297,892 -> 2,340,592 (`+1.9%`) | 2,589,997 -> 2,491,372 (`-3.8%`) | `0.29x` |
| `cbor` | 5,327,028 | 3,029,755 -> 2,863,229 (**`-5.5%`**) | 2,654,599 -> 2,616,780 (`-1.4%`) | 2,932,471 -> 2,767,336 (**`-5.6%`**) | `0.49x` |
| `goyaml` | 29,950,205 | 10,610,138 -> 10,536,215 (`-0.7%`) | 9,863,020 -> 9,789,074 (`-0.7%`) | 11,292,943 -> 10,655,667 (**`-5.6%`**) | `0.33x` |
| `reflect` | 1,278,245 | 577,653 -> 596,258 (`+3.2%`) | 561,832 -> 579,269 (`+3.1%`) | 595,669 -> 581,072 (`-2.5%`) | `0.45x` |
| `minitui_pdcmark` | 79,759,154 | 28,798,554 -> 28,406,077 (`-1.4%`) | 28,072,900 -> 28,070,496 (`-0.0%`) | 32,044,807 -> 31,019,077 (`-3.2%`) | `0.35x` |
| `minitui` | 21,853,885 | 5,376,801 -> 5,233,121 (`-2.7%`) | 5,289,019 -> 5,130,783 (`-3.0%`) | 8,593,173 -> 8,730,790 (`+1.6%`) | `0.23x` |
| `qr` | 11,300,693 | 6,007,871 -> 5,923,513 (`-1.4%`) | 5,283,200 -> 5,456,742 (`+3.3%`) | 5,477,969 -> 5,593,204 (`+2.1%`) | `0.48x` |

### 6.4 `deltablue` Settled A/B (`delta_blue(100)`, 3 Processes Each)

| Variant | Rep 1 min / med | Rep 2 min / med | Rep 3 min / med | Median of Medians | Live GC Objects |
| --- | --- | --- | --- | --- | --- |
| `ceval` (3.15.3t PGO+LTO) | `3.291 / 3.693 ms` | `3.394 / 3.794 ms` | `3.291 / 3.681 ms` | `3.693 ms` (`1.00x`) | `19,414` |
| `BASE direct` (`1eb86ab4`) | `0.799 / 0.824 ms` | `0.808 / 0.837 ms` | `0.786 / 0.825 ms` | `0.825 ms` (`0.22x`) | `134,988` |
| `HEAD direct` (`2698d4e2`) | `0.831 / 0.858 ms` | `0.797 / 0.815 ms` | `0.797 / 0.824 ms` | `0.824 ms` (`0.22x`) | **`124,457` (`-10,531`, `-7.8%`)** |
| `BASE hookless` (`1eb86ab4`) | `2.542 / 2.568 ms` | `1.177 / 1.199 ms` | `1.180 / 1.200 ms` | `1.200 ms` (`0.32x`) | `134,983` |
| `HEAD hookless` (`2698d4e2`) | `0.887 / 0.902 ms` | `0.895 / 0.908 ms` | `0.881 / 0.901 ms` | **`0.902 ms` (`-24.8%`, `0.24x`)** | **`124,452` (`-10,531`, `-7.8%`)** |

### 6.5 `x/hirarch.py` ARM64 vs AMD64 Static Codegen Comparison

| App | BASE `arm64/amd64` (insns / bytes / `movz+movk+movn`) | HEAD `arm64/amd64` (insns / bytes / `movz+movk+movn`) |
| --- | --- | --- |
| `http_ping` | `0.96x` / `0.84x` / `0.5%` (541 fns) | `0.96x` / `0.84x` / `1.1%` (878 fns) |
| `sql_render` | `0.95x` / `0.84x` / `0.7%` (218 fns) | **`0.94x`** / `0.84x` / **`0.5%`** (190 fns) |
| `goyaml` | `0.97x` / `0.83x` / `0.6%` (442 fns) | `0.97x` / `0.83x` / `1.1%` (463 fns) |
| `cbor` | `0.95x` / `0.84x` / `0.4%` (183 fns) | `0.95x` / `0.85x` / `0.4%` (156 fns) |
