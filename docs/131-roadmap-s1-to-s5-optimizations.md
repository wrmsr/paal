# 131 - Roadmap S1 to S5 Optimizations: Frameless Widening, PEA, Close-If-Nofin, Fast Calls/Attrs, and Footprint Gating

## 1. Summary

This session implemented, measured, and verified the full short-term optimization sequence approved from
`docs/129-user-app-perf-profiling-and-roadmap.md`: **`S1 -> S2 -> S4 -> S3 -> S5`** (explicitly excluding `S6` and
`M1`--`M6`), landing seven implementation commits on `master` (measured pre-rebase against baseline `d55069f9` and
subsequently rebased cleanly onto `645fbfbc` through `aab6c7c5`):

| Commit | Milestone | Summary |
| --- | --- | --- |
| `850ca5be` | **S1** | Frameless `[FL]` allowlist widening, `__contains__` splicing, and pure-C helpers (`tuple`, `list`, `str.join`, `int`, `float`, `bool`) |
| `0a0662f8` | **S2** | PEA `BuildTuple@Contains` folding and inline-values (`__dict__`) `VirtualRecord` support in `deopt_vm` and Vault |
| `55a11946` | **S4** | `ll_close_sr_if_nofin` and `ll_close_unique_if_nofin` follow-ups (deferred-RC, no-cb weakrefs, iterators, subclasses, unique managed dicts, cap 32) |
| `baec7eb3` | **S3** | Fast `call_ex` / `call_kw_py` / `call_map_ctor` (`paal/_rt/calls.cc`) and cached `Generic:LOAD_ATTR` method lookup (`ll_load_method_cached`) |
| `41cccf6f` | **S5** | Tightened `is_compact` (`64` blocks / `320` ops), gated straight-line `StoreField` inline expansion, trimmed cold `old0 == NULL` path |
| `f073ba63` | **Fix** | PEA constructor `init_rewind_clean` soundness fix (`ObjState.pre_init_vids`) unmasked by S2 during full pytest |
| `aab6c7c5` | **Fix** | PEA `_detect_new_rebound_local` field-key iteration fix, exact-frame `Box*` preservation in `commitliveness.py`, and compact non-`__init__` `StoreField` refinement |

### Headline Idle-Host Results (`d55069f9 -> 06deb01c`, CPython 3.15.3t PGO+LTO)

- **`x/hirbench.py real` (18 apps):**
  - `hir direct` raw geomean **`-2.57%`** (`0.4912x -> 0.4880x` vs `ceval`, **2.05x faster than CPython 3.15.3t**); core 4 apps (`http_ping`, `marshal`, `json_stream`, `sql_render`) **`-3.60%` raw** (`0.5435x -> 0.5285x` vs `ceval`).
  - Top `hir direct` wins: `btreemap` **`-10.0%`**, `http_ping` **`-7.8%`** (`0.65x -> 0.59x`, `-446` gen cache lines, `-105 KB` entered), `minitui_pdcmark` **`-5.7%`**, `marshal` **`-5.1%`**, `goyaml` **`-4.5%`** (`-229` gen cache lines), `docwrap` **`-3.5%`**, `qr` **`-3.3%`**, `cbor` **`-2.8%`** (`-8.87%` instructions).
  - Total generated code across all 18 apps dropped **`-5.1%` (`-681 KB`)** in `hir`, **`-6.0%` (`-913 KB`)** in `hir direct`, and **`-5.9%` (`-908 KB`, `-11.6%` interpreter leaves)** in `hir no hook`.
- **`x/hirbench.py game` (10 apps):** `hir direct` **`-3.43%` raw / `-4.84%` vs `ceval`** (`0.1776x -> 0.1690x`), led by `ray_nt` (**`-34.1%`**, `554.8 -> 365.5 us`) and `records` (**`-10.1%` `hir` / `-8.0%` `hir direct`**).
- **`x/hirbench.py numeric` (7 apps):** `hir` **`-4.01%` raw** (`0.0298x -> 0.0281x`), `hir direct` **`-2.53%` raw** (`0.0261x -> 0.0250x`).
- **`x/hirbench.py glue` (7 apps):** `hir` **`-3.87%` vs `ceval`** (`0.1546x -> 0.1486x`), `hir direct` **`-1.26%` vs `ceval`** (`0.1476x -> 0.1458x`).
- **Verification:** `make fgc` clean (`1,256` files), `_rt` helper count **`30 <= 30`**, Darwin `-U__linux__ -Werror` clean on both `g++` and `clang++`, full pytest **`5,216 passed, 0 failed`**, `--hir-refs 8` **`911 passed, 0 failed`**, `--hookless` **`669 passed, 0 failed`**, `x/selfcompile.py --arch both` **`18,215/18,222` (`0` errors)**, CPython stdlib soaks **0 differing across all 4 modes** (111-module hooked & hookless, 24-module hooked/hookless/rote/vault), and 3-layer TSan **`16/16` + 4-thread S1--S5 stress with 0 warnings**.

---

## 2. Environment & Measurement Methodology

- **Host:** Linux `x86_64`, AMD Ryzen Threadripper 3960X (24 cores / 48 threads, Zen 2, 512 KB L2 per core), 251 GiB RAM.
- **Interpreter:** `./python` -- CPython `3.15.3` free-threading (`3.15.3t`, `py_gil_disabled=True`), built with PGO + LTO (`--enable-shared`), GCC 13.3.0.
- **Runtime build (`paal/_rt*.so`):** Non-sanitizer (`tsan=False, asan=False, ubsan=False`), `len(_rt.get_helper_addrs()) == 30`.
- **A/B Isolation:** Baseline (`d55069f9`) and final (`06deb01c`) were checked out in separate worktrees with their own matching non-sanitizer `paal/_rt*.so` binaries. All final timing suites (`x/hirbench.py` and `x/hirvary.py --foot`) were executed sequentially on an idle host with zero concurrent background jobs.

---

## 3. Implemented Optimizations & Engineering Decisions

### 3.1 S1 (`850ca5be`): Frameless `[FL]` Widening, `__contains__` Splicing, and Pure-C Helpers

- **Goal:** Break the transitive `CallKnown(callee_not_fl)` / `CallBound(callee_not_fl)` bottleneck identified in `docs/129` Section 3.3 (`456 + 94` blocked callers).
- **Changes:**
  - Widened `framelessrules.py`, `framelessplan.py`, `callframeless.py`, `calls.py`, `mirlowering.py`, `resuming.py`, and `deopt_vm.cc` / `hir_frames.cc` to allow spill-slot-backed `LoadStack`, `Leaf:TO_BOOL`, `CallBuiltin` (`tuple1`, `list1`, `str.join`, `int`, `float`, `bool`, etc.), `Generic:LOAD_ATTR` (`ll_getattr_site_frameless`), and frameless constructor / spliced-body paths while preserving exact lazy frame reconstruction on soft deopt (`FRAMELESS_SOFT_DEOPT`).
  - Added `__contains__` dunder splicing (`splicing.py`, `spliceprofit.py`, `lifting/builtins.py`) and pure-C fast helpers in `paal/llpy/lib/builtins.py`, `paal/llpy/lib/calls.py`, and `paal/llpy/lib/strbuiltins.py`.
- **Tests:** Added `test_s1_*` coverage in `paal/hir/tests/test_direct_entries.py` and dual-arch Vault relocation tests in `paal/hir/vault/tests/test_modern.py`.

### 3.2 S2 (`0a0662f8`): PEA `BuildTuple@Contains` + Inline-Values `VirtualRecord` in `deopt_vm`

- **Goal:** Lift the two highest-ROI PEA blockers from `docs/129` (`BuildTuple@Contains` and `AllocInstance@abort_no_mat` on non-slotted inline-values classes).
- **Changes:**
  - **S2a (`BuildTuple@Contains`):** Lifted polymorphic `needle in BuildTuple` (`len <= 4`) to `Contains(kind=None)` (guarded by `_SPECULATED` despecialization) and folded virtual `BuildTuple@Contains` in `steprules_guards.py` + `foldoprules.py` into short-circuiting identity-first (`IsSame`) + `PolyEq` chains, preserving NaN identity semantics, custom `__eq__` ordering/deopt, and frameless eligibility.
  - **S2b (Inline-Values `VirtualRecord`):** Lifted the `finalize.py` abort for `AllocDesc` classes with `Py_TPFLAGS_INLINE_VALUES` and cached split keys. Added `REC_FIELD_INLINE_OBJ` handling to `paal/_rt/deopt_vm.cc` (`OP_MAT_RECORD_ALLOC`, calling `_PyDictValues_AddToInsertionOrder`), added `store_attr_values_fresh_inline` to `virtuals.py` for the non-deopt-VM fallback, and added `StorePlanCheck(slot=False)` in Vault `analyzerules.py` for `InlineKeysPreseed`. Preserved exact attribute insertion order across CFG merges (`merging.py`, `loopanalysis.py`), deferred materialization, and cold snapshots (`commitsnap.py`).
- **Measured Impact:** Unlocked 78 inline-values `AllocInstance` eliminations and 28 `BuildTuple@Contains` folds across 7 real apps (`goyaml` `-1.52%` insns, `http_ping` `-1.38%`, `cbor` `-9.07%` cumulative).
- **Tests:** Added `test_s2_build_tuple_contains_and_inline_values_virtual_record` (`test_escape.py`), `deopt_vm` inline-values tests (`test_deopt_vm.py`), and Vault tests (`vault/test_modern.py`).

### 3.3 S4 (`55a11946`): `ll_close_sr_if_nofin` & `ll_close_unique_if_nofin` Follow-Ups

- **Goal:** Eliminate the remaining high-frequency no-finalizer rejections falling through `ll_close_sr_if_nofin` into `hir_deopt_vm`.
- **Changes (`paal/llpy/lib/containers.py`, `paal/_rt/layout.cc`, `paal/hir/vault/reloccommon.py`):**
  - Added deferred-RC (`_Py_REF_DEFERRED`) fast handling, zero-callback weakref handling under `weakrefs_lock`, and unique-close support for `enumerate`, `reversed`, `list_reverseiterator`, `PyCFunction`, `itertools.accumulate`, `itertools.chain`, `collections._deque_iterator`, `tuple`/`list` subclasses without custom finalizers, and uniquely-owned managed dicts.
  - Raised the inline-values field scan cap to `32` and added `fast_min` with a `<= 4` distinctness cap to keep cyclic/duplicate-reference alias bounds sound and cheap.
- **Tests:** Added comprehensive unit + `--hir-refs 8` tests in `paal/hir/tests/test_refcounts.py` and Vault relocation tests in `paal/hir/vault/tests/test_modern.py`.

### 3.4 S3 (`baec7eb3`): Fast `CallEx` / `CallKw` / `CallMapCtor` and Cached `Generic:LOAD_ATTR` Methods

- **Goal:** Reduce `_rt` call-protocol overhead (`rt::call_ex`, `rt::call_kw_py`, `rt::call_map_ctor`) and megamorphic `Generic:LOAD_ATTR` overhead (`2,813` sites across `real`).
- **Changes:**
  - **`paal/_rt/calls.cc`:** Probed `slot_tp_init` and added a 64-entry TSan-safe seqlock `ctor_init_cache`; factored `invoke_frameless_raw`; added `extract_kwargs_dict` (lock-free on uniquely-owned dicts, critical-section protected on shared dicts) and `bind_borrowed_dict_args` (handling positional, PEP 570 posonly, kwonly, `*args`, `**kwargs`, defaults, and kwdefaults); extended `call_kw_py` (`call_kw_ctor`), `call_ex` (`call_ex_ctor`, `call_ex_c_vectorcall`, `call_ex_dict_fn`, `call_ex_with_kwargs`), and `call_map_ctor` (frameless in tuple & list loops).
  - **Key S3 tuning (`noinline` cold splits):** Marked `call_kw_ctor`, `call_ex_ctor`, `call_ex_c_vectorcall`, `call_ex_dict_fn`, and `call_ex_with_kwargs` `__attribute__((noinline))` so the hot `kwargs == nullptr` positional `call_ex` path avoids extra stack-frame/callee-saved spills (`rt::call_ex` on `sql_render` dropped from `41,910` to `36,140` instructions).
  - **`paal/llpy/lib/attrs.py` & `paal/hir/lowering/generic.py` & `mirlowering.py`:** Added `ll_load_method_cached`, sharing `ABSENT_KEY_CACHE` across inline-values and dict-less/slotted types with a negative sentinel `ptr(1)` for custom descriptors (preventing repeated cache misses on descriptors such as `PartRenderer._render` in `sql_render`), falling back cleanly to `_Py_LoadAttr_StackRefSteal`. Routed `ll_getattr_site_frameless` misses through `FRAMELESS_SOFT_DEOPT`.
- **Tests:** Added `test_s3_call_ex_kw_map_ctor_and_load_method_cached` (`test_direct_entries.py`) and cross-process / dual-arch Vault relocation tests (`vault/test_modern.py`).

### 3.5 S5 (`41cccf6f`, refined in `aab6c7c5`): Compact Threshold & Straight-Line `StoreField` Footprint Gating

- **X-ray Diagnosis:** Per-function MIR attribution on `http_ping` (`IoPipeline.__init__` 93 KB, `IoPipeline.destroy` 78 KB), `goyaml` (`parse_map` 127 KB, `parse_flow_map` 114 KB, `node_to_value` 108 KB), and `minitui` (`TextArea._handle_view_key` 55 KB) showed two primary I-cache bloat sources:
  1. `StoreField` (`store_attr_values_keep_fast_inline`) emitted **48--65 HOT + 17--31 COLD MIR instructions (~1 KB/site)** -- 50.1% of HOT MIR in `IoPipeline.__init__` -- and double-locked the mutex on every fresh `__init__` attribute (`old_mt == NULL` -> unlock -> return 0 -> call `ll_store_attr_values_keep_named`).
  2. `st.is_compact` (`220` blocks, `900` ops) kept `e.inline_fast` enabled across 50--93 KB functions.
- **Kept Changes:**
  - `paal/hir/lowering/mirlowering.py`: Tightened `COMPACT_MAX_BLOCKS = 64`, `COMPACT_MAX_OPS = 320`.
  - `paal/hir/lowering/attributes.py` (`_store_field_keep`): Gated heavy inline `StoreField` expansion to `e.inline_fast and (e.b.in_loop or not is_init)` (where `is_init` checks both `e.code.co_name == '__init__'` and spliced `state.callee.func.__code__.co_name == '__init__'`), keeping large functions and straight-line `__init__` methods compact via `ll_store_attr_*_keep*` while preserving inline overwrites in compact non-`__init__` methods (`game:fasta` `Random.next`, `game:scheduler` `Worker.run`/`Logger.run`/`Scheduler.send`).
  - `paal/llpy/lib/attrs.py`: Trimmed the cold `old0 == NULL` insertion-order code out of `store_attr_values_keep_fast_inline`, delegating first writes cleanly to `ll_store_attr_values_keep_named`.
- **Ablated & Rejected S5 Ideas (measured via `x/hirvary.py`):**
  - `CHECK_BREAKER_DIRECT_LEAVE`: `+20.7%` regression on `goyaml` (10 ms calls hit 5 ms `eval_breaker` switch ticks -> deopt storms).
  - `ISINSTANCE_COMPACT_GATE` (`+1.6%`) and `ll_guard_func_mon` (`+0.1%`): regressed `goyaml`'s recursive non-loop parser functions (`node_to_value`, `parse_map`).
  - `FL_REQUIRE_READY_NOT_SMALL`, `FL_CALL_LOOP_OR_SMALL_ONLY`, and `LARGE_CALLER_BC_BYTES`: neutral (`1.000x`) on `http_ping`.

### 3.6 Bugs Caught & Fixed During Verification (`f073ba63`, `aab6c7c5`)

Rigorous full-suite verification, idle-host `game` benchmarking, and `x/hirarch.py` caught three real PEA bugs unmasked by S2:

1. **Constructor `init_rewind_clean` soundness (`f073ba63`):** Full pytest (`test_m13_stores_and_varargs.py::test_top_level_store_keeps_and_fresh_ctor_stores` under `Forcing(leave=3)`) caught a latent PEA bug where `get_virtual_for_write` mutated a pre-existing virtual container (`sink.append(self)`) without clearing `init_rewind_clean` on active constructors. Added `ObjState.pre_init_vids` (regenerating `paal/hir/_dataclasses.py`), cleared `init_rewind_clean` on writes to pre-existing virtuals and on `StoreLocal`/`SwapLocal`/`MaterializeLocal`, and updated two stale graph assertions surpassed by S2 (`test_m11_lockfree_and_pure.py`, `test_ctor_splicing.py`).
2. **Loop-rebound inline-values `AllocDesc` crash (`aab6c7c5`):** Idle-host `x/hirbench.py game` flagged a `+59%` regression on `records` because `Order.total` silently failed optimizing compilation with `KeyError` in `loopanalysis.py:_detect_new_rebound_local` (`for fk in first_keys:` iterated the structured `(inline_order, other_keys)` tuple from `fields_layout_key()` instead of `bost.fields`). Iterating `first_fields` directly fixed `Order.total` and turned `records` into a **`-10.1%` / `-8.0%`** win over baseline.
3. **Exact-frame `Box*` deletion (`aab6c7c5`):** Running `x/hirarch.py http_ping` raised `VerifyError: v13 (Generic) runs on a frame holding v9, a Rep.INT` on `_Amd64Isel._cmpswap` (`if op in (NCMPI + CFLT, NCMPI + CFLE):`). When S2 `BuildTuple@Contains` unwrapped `BoxInt(v9)`, `commitliveness.py:cleanup_dead_unwrapped_boxes` deleted `BoxInt(v9)` even though it was live on an exact `Generic` `FrameState.stack`. Factored `_keep_state_boxes` across both `cleanup_scalar_box_loads` and `cleanup_dead_unwrapped_boxes` to preserve boxes referenced in exact frames (`Generic`, `observed=True` `Release`), `pending`/`live`, `e.local is not None`, `Leave` states, and `CalleeFrame.ctor_inst`. Added regression tests for both in `test_escape.py::test_s2_pea_loop_rebound_inline_record_and_generic_exact_box`.

---

## 4. Idle-Host Before vs After Benchmarks (`d55069f9 -> 06deb01c`)

### 4.1 `x/hirbench.py real` (18 Apps)

| Workload | `hir` (ms, `base -> final`) | `hir direct` (ms, `base -> final`, `%`) | `hir no hook` (ms, `base -> final`, `%`) | `hir direct/ceval` (`base -> final`) |
| --- | ---: | ---: | ---: | ---: |
| `http_ping` | `5.709 -> 5.672` | `5.998 ->` **`5.532`** (**`-7.8%`**) | `5.783 ->` **`5.524`** (**`-4.5%`**) | `0.65x ->` **`0.59x`** |
| `marshal` | `2.831 -> 2.760` | `2.831 ->` **`2.688`** (**`-5.1%`**) | `2.853 -> 2.936` (`+2.9%`) | `0.61x ->` **`0.59x`** |
| `json_stream` | `3.122 -> 3.118` | `3.032 -> 3.030` (`-0.1%`) | `3.529 -> 3.539` (`+0.3%`) | `0.51x -> 0.52x` |
| `sql_render` | `2.226 ->` **`2.155`** | `2.159 ->` **`2.131`** (`-1.3%`) | `2.335 ->` **`2.294`** (`-1.8%`) | `0.43x -> 0.43x` |
| `http_sha1` | `108.87 -> 108.93` | `108.01 -> 109.73` (`+1.6%`) | `110.64 -> 112.31` (`+1.5%`) | `0.89x -> 0.91x` |
| `dataclasses` | `3.393 -> 3.451` | `3.380 ->` **`3.325`** (`-1.6%`) | `3.645 -> 3.689` (`+1.2%`) | `0.46x -> 0.47x` |
| `docwrap` | `4.653 ->` **`4.478`** | `4.643 ->` **`4.481`** (**`-3.5%`**) | `4.845 -> 4.865` (`+0.4%`) | `0.70x ->` **`0.69x`** |
| `abnf` | `1.368 ->` **`1.327`** | `1.313 ->` **`1.295`** (`-1.4%`) | `1.427 ->` **`1.400`** (`-1.9%`) | `0.71x -> 0.73x` |
| `jmespath` | `20.248 ->` **`19.889`** | `19.919 ->` **`19.767`** (`-0.8%`) | `20.526 ->` **`19.938`** (`-2.9%`) | `0.76x ->` **`0.75x`** |
| `jq` | `5.256 -> 5.348` | `4.857 -> 4.890` (`+0.7%`) | `5.262 -> 5.302` (`+0.8%`) | `0.41x -> 0.41x` |
| `btreeseq` | `5.469 -> 5.483` | `5.276 -> 5.430` (`+2.9%`) | `5.901 ->` **`5.793`** (`-1.8%`) | `0.49x -> 0.52x` |
| `btreemap` | `2.682 ->` **`2.610`** | `2.571 ->` **`2.314`** (**`-10.0%`**) | `2.600 ->` **`2.426`** (**`-6.7%`**) | `0.32x ->` **`0.30x`** |
| `cbor` | `2.995 -> 3.015` | `2.708 ->` **`2.632`** (**`-2.8%`**) | `2.662 -> 2.715` (`+2.0%`) | `0.50x -> 0.50x` |
| `goyaml` | `10.889 ->` **`10.662`** | `10.418 ->` **`9.950`** (**`-4.5%`**) | `10.568 ->` **`10.007`** (**`-5.3%`**) | `0.34x ->` **`0.33x`** |
| `reflect` | `0.573 -> 0.573` | `0.565 ->` **`0.561`** (`-0.8%`) | `0.579 ->` **`0.577`** (`-0.5%`) | `0.43x -> 0.44x` |
| `minitui_pdcmark` | `29.518 ->` **`28.886`** | `30.523 ->` **`28.777`** (**`-5.7%`**) | `30.977 ->` **`30.618`** (`-1.2%`) | `0.38x ->` **`0.36x`** |
| `minitui` | `5.278 -> 5.338` | `5.616 ->` **`5.508`** (`-1.9%`) | `7.970 -> 8.053` (`+1.0%`) | `0.25x -> 0.25x` |
| `qr` | `6.043 -> 5.996` | `5.451 ->` **`5.273`** (**`-3.3%`**) | `5.348 -> 5.351` (`+0.0%`) | `0.47x ->` **`0.46x`** |
| **Geomean (18 apps)** | **raw `-0.97%`** | **raw `-2.57%`** (`0.4912x ->` **`0.4880x`**) | **raw `-0.94%`** | `0.4912x ->` **`0.4880x`** |
| **Geomean (Core 4)** | **raw `-1.63%`** | **raw `-3.60%`** (`0.5435x ->` **`0.5285x`**) | **raw `-0.80%`** | `0.5435x ->` **`0.5285x`** |
| **Total Code Size** | `13,374 ->` **`12,693 KB`** (`-5.1%`) | `15,161 ->` **`14,248 KB`** (`-6.0%`) | `15,303 ->` **`14,395 KB`** (`-5.9%`) | -- |
| **Interpreter Leaves** | `7,432 ->` **`7,208`** (`-3.0%`) | `7,941 ->` **`7,855`** (`-1.1%`) | `7,891 ->` **`6,974`** (`-11.6%`) | -- |

*(Note: `ceval` itself measured `0.9807x` faster in the second `real` sweep, so both raw `final/base` and `vs ceval` geomeans are shown above.)*

### 4.2 `x/hirbench.py game`, `numeric`, and `glue`

| Suite / Workload | `hir` (`base -> final`) | `hir direct` (`base -> final`) | `hir no hook` (`base -> final`) | `hir direct/ceval` (`base -> final`) |
| --- | ---: | ---: | ---: | ---: |
| **`game` geomean (10)** | **raw `-1.19%`** (`0.2104x -> 0.2048x`) | **raw `-3.43%`** (`0.1776x ->` **`0.1690x`**) | **raw `-2.18%`** (`0.1793x ->` **`0.1728x`**) | **`-4.84%`** |
| `game:ray_nt` | `561.3 ->` **`529.3 us`** | `554.8 ->` **`365.5 us`** (**`-34.1%`**) | `428.1 ->` **`394.8 us`** (`-7.8%`) | `0.26x ->` **`0.17x`** |
| `game:records` | `220.7 ->` **`198.5 us`** (**`-10.1%`**) | `218.9 ->` **`201.5 us`** (**`-8.0%`**) | `215.5 ->` **`201.3 us`** (**`-6.6%`**) | `0.26x ->` **`0.24x`** |
| `game:ray_dc` | `341.0 ->` **`328.4 us`** (`-3.7%`) | `188.1 -> 192.3 us` | `199.7 -> 204.9 us` | `0.09x -> 0.09x` |
| `game:fasta` | `538.6 -> 566.0 us` | `532.7 -> 534.3 us` | `555.0 ->` **`546.6 us`** | `0.55x ->` **`0.54x`** |
| `game:scheduler` | `363.0 -> 363.8 us` | `306.6 -> 315.7 us` | `322.5 -> 326.4 us` | `0.42x -> 0.43x` |
| **`numeric` geomean (7)** | **raw `-4.01%`** (`0.0298x ->` **`0.0281x`**) | **raw `-2.53%`** (`0.0261x ->` **`0.0250x`**) | **raw `-2.84%`** (`0.0310x ->` **`0.0296x`**) | **`-4.20%`** |
| `numeric:counter_loop` | `2,959 ->` **`2,388 ns`** (`-19.3%`) | `2,531 ->` **`2,393 ns`** (`-5.5%`) | `3,203 ->` **`2,861 ns`** (`-10.7%`) | `0.02x -> 0.02x` |
| `numeric:int_loop` | `3,599 ->` **`3,460 ns`** (`-3.9%`) | `3,542 ->` **`3,372 ns`** (`-4.8%`) | `4,206 -> 4,260 ns` | `0.02x -> 0.02x` |
| **`glue` geomean (7)** | **raw `-0.83%`** (`0.1546x ->` **`0.1486x`**) | `0.1476x ->` **`0.1458x`** (`-1.26%` vs ceval) | `0.1540x ->` **`0.1512x`** (`-1.87%` vs ceval) | **`-1.26%`** |

### 4.3 Paired Footprint & Instruction Count (`x/hirvary.py --foot --jobs 2 --repeat 3`, `direct_entries=True`)

```bash
./python x/hirvary.py --foot --jobs 2 --repeat 3 \
  http_ping,marshal,sql_render,cbor,dataclasses,abnf,goyaml,btreemap \
  base=@/tmp/paal-opt/snap_base\;install:direct_entries=True \
  final=@/tmp/paal-opt/snap_final\;install:direct_entries=True
```

| App | Least ms (`base -> final`) | Total Instructions (`base -> final`, `%`) | Gen Cache Lines (`base -> final`) | Entered Code KB (`base -> final`) |
| --- | ---: | ---: | ---: | ---: |
| `http_ping` | `5.824 ->` **`5.531`** (`-5.0%`) | `728,662 ->` **`704,786`** (**`-3.28%`**) | `7,563 ->` **`7,117`** (**`-446`**) | `1,557 ->` **`1,452 KB`** (`-105 KB`) |
| `marshal` | `2.092 -> 2.090` (`-0.1%`) | `321,446 -> 323,447` (`+0.62%`) | `1,427 -> 1,425` (`-2`) | `217 ->` **`207 KB`** (`-10 KB`) |
| `sql_render` | `2.087 ->` **`2.037`** (`-2.4%`)* | `996,263 ->` **`995,738`** (`-0.05%`) | `3,021 ->` **`2,998`** (`-23`) | `369 ->` **`364 KB`** (`-5 KB`) |
| `cbor` | `2.701 ->` **`2.630`** (`-2.6%`)** | `4,439,175 ->` **`4,045,517`** (**`-8.87%`**) | `1,303 ->` **`1,223`** (`-80`) | `226 -> 249 KB` |
| `dataclasses` | `3.377 ->` **`3.343`** (`-1.0%`) | `2,946,971 ->` **`2,859,103`** (**`-2.98%`**) | `746 ->` **`710`** (`-36`) | `57 ->` **`51 KB`** (`-6 KB`) |
| `abnf` | `1.304 ->` **`1.296`** (`-0.6%`) | `2,916,540 ->` **`2,874,938`** (`-1.43%`) | `1,713 -> 1,786` (`+73`) | `172 -> 177 KB` |
| `goyaml` | `10.351 ->` **`10.034`** (`-3.1%`) | `24,127,991 ->` **`23,760,152`** (**`-1.52%`**) | `11,536 ->` **`11,307`** (**`-229`**) | `2,444 ->` **`2,390 KB`** (`-54 KB`) |
| `btreemap` | `2.566 ->` **`2.320`** (**`-9.6%`**)** | `13,323,206 ->` **`12,364,748`** (**`-7.19%`**) | `1,311 -> 1,337` (`+26`) | `247 ->` **`242 KB`** (`-5 KB`) |

*\*`sql_render` `base` hit bimodal `3.45 ms` in 2/3 `hirvary` repeats vs 0/3 (`2.04--2.16 ms`) in `final`. \*\*Under `hirvary`'s shorter 2-at-a-time warmup, `cbor` and `btreemap` still exhibit occasional settle bimodality on 2/3 repeats (median `4.58 ms` / `3.62 ms`), while settled single-process `x/hirbench.py real` and `hirvary` least both confirm `-2.8%` / `-10.0%` wins alongside `-8.87%` / `-7.19%` total instruction reductions.*

### 4.4 Cross-Arch Static Codegen (`x/hirarch.py`, `amd64` vs `arm64`)

| App | Compiled Fns (`base -> final`) | `amd64` Bytes (`base -> final`) | `arm64` Bytes (`base -> final`) | `arm64 / amd64` Ratio | `arm64` `movz/movk/movn` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `http_ping` | `436 -> 456` | `4,065,040 ->` **`3,834,137`** (**`-5.7%`**) | `3,408,896 ->` **`3,213,560`** (**`-5.7%`**) | `0.84x` | `4,262 ->` **`3,815`** (`0.5%`) |
| `goyaml` | `455 -> 444` | `5,630,755 ->` **`5,375,252`** (**`-4.5%`**) | `4,712,560 ->` **`4,484,112`** (**`-4.8%`**) | `0.83x` | `7,345 ->` **`6,867`** (`0.6%`) |
| `sql_render` | `168 -> 188` | `731,729 -> 905,906` (+20 fns) | `623,744 -> 761,224` (+20 fns) | `0.84x` | `763 -> 898` (`0.5%`) |

*(On `http_ping`, `IoPipeline.__init__` shrank from `12,946 -> 10,338` `amd64` instructions (`-20.1%`) and `13,364 -> 10,672` `arm64` instructions (`-20.1%`).)*

---

## 5. Verification Matrix

| Gate | Command / Scope | Commit | Result |
| --- | --- | --- | --- |
| Format / Gen / Check | `make fgc` (`fixdocstrings`, `ruff`, dataclass/matcher/manifest/gitgenerated, `flake8`, `mypy`) | `06deb01c` | **PASS** (`0` issues across `1,256` files) |
| `_rt` helper cap | `len(_rt.get_helper_addrs()) <= 30` | `06deb01c` | **PASS** (`30 / 30`) |
| Non-sanitizer `_rt` | `_rt.get_build_info()` | `06deb01c` | **PASS** (`tsan=False, asan=False, ubsan=False`, 3.15.3t) |
| Darwin C++ syntax | `-U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror` on all `paal/_rt/*.cc` (`g++` & `clang++`) | `fb479cf5`* | **PASS** (`0` warnings / errors) |
| Full pytest | `./python -m pytest -n 32 paal` | `06deb01c` | **PASS** (`5,216 passed, 213 skipped, 8 xfailed, 0 failed`) |
| Refcount leak gate | `./python -m pytest -n 32 --hir-refs 8 paal/hir/tests paal/llpy/tests paal/hir/vault/tests` | `06deb01c` | **PASS** (`911 passed, 0 failed`) |
| Hookless suite | `./python -m pytest -n 32 --hookless paal/tests` | `06deb01c` | **PASS** (`669 passed, 26 skipped, 0 failed`) |
| Rote engine suite | `./python -m pytest -n 24 --engine rote paal/tests` | `fb479cf5`* | **PASS** (`617 passed, 77 skipped`; 1 expected skip-style failure on explicit `hookless=True` test) |
| Dual-arch selfcompile | `./python x/selfcompile.py --arch both --jobs 16` (`amd64` + `arm64`) | `06deb01c` | **PASS** (`18,215/18,222` compiled, `7` refused, `0` errors) |
| Stdlib soak (24 mod, `hir`) | `./python -m paal.tools.soak --engine hir --jobs 16` | `06deb01c` | **PASS** (`24 modules, 0 differing (2 known)`) |
| Stdlib soak (24 mod, `hookless`) | `./python -m paal.tools.soak --engine hir --hookless --jobs 16` | `06deb01c` | **PASS** (`24 modules, 0 differing (1 known)`) |
| Full stdlib soak (111 mod, `hir`) | `./python -m paal.tools.soak --engine hir --full --jobs 16` | `fb479cf5`* | **PASS** (`111 modules, 0 differing (6 known)`) |
| Full stdlib soak (111 mod, `hookless`) | `./python -m paal.tools.soak --engine hir --full --hookless --jobs 16` | `fb479cf5`* | **PASS** (`111 modules, 0 differing (10 known)`) |
| Stdlib soak (24 mod, `rote` & `vault`) | `soak --engine rote` and `soak --engine hir --vault-dir` | `fb479cf5`* | **PASS** (`24 modules, 0 differing (2 known)` each) |
| 3-Layer TSan (`.venv-tsan`) | `paal/mir/tests/test_tsan.py`, `paal/tests/test_tsan.py`, plus 4-thread S1--S5 stress test | `fb479cf5`* | **PASS** (`16/16` + custom stress, `0` TSan warnings) |

| Post-rebase gate (`645fbfbc..aab6c7c5`) | Rebuilt `_rt`, `make fgc`, Darwin `g++`/`clang++` `calls.cc`, `--hir-refs 8` (`test_315_regressions`, `test_direct_entries`, `test_escape`, `test_attributes`, `test_refcounts`, `test_cross_arch`, `vault/test_modern`) | `aab6c7c5` | **PASS** (`161 passed, 0 failed`, `30/30` helpers) |

*\*No files under `paal/_rt/`, `paal/llpy/`, or `paal/rote/` changed between `fb479cf5` and `06deb01c` (`06deb01c` touched only `loopanalysis.py`, `commitliveness.py`, `attributes.py`, and two HIR test files); pre-rebase SHAs (`f28193bd..06deb01c`) correspond to rebased `850ca5be..aab6c7c5` atop `645fbfbc`.*

---

## 6. Caveats & Scope Notes

- **Scope:** Per approval, this series covers `S1`, `S2`, `S4`, `S3`, and `S5` only; `S6` (`hookless` `local_monitors_active`) and mid-term `M1`--`M6` remain for follow-up sessions.
- **Cross-Arch (`arm64` / macOS):** No native Apple M4 Darwin hardware is available in this environment. `arm64` codegen was validated statically via `test_cross_arch.py`, Vault dual-arch relocation tests, `x/selfcompile.py --arch both`, and `x/hirarch.py`, and Darwin C++ portability was validated with `-U__linux__ -Wall -Wextra -Wno-unused-parameter -Werror` on both `g++` and `clang++`.
- **Upstream `pyperformance`:** The pre-existing `.venv-pyperf` in this workspace is pinned to CPython `3.15.2` rather than `3.15.3t`, so steady-state timing comparisons focused on the PGO+LTO `3.15.3t` `x/hirbench.py` (`real`, `game`, `numeric`, `glue`) and `x/hirvary.py --foot` suites.
