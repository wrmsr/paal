# 114 - Cold-Code Reduction, Generic QBE Stackmaps, and the HIR Deopt Mini-VM

> **Status:** Complete & Verified — **Track A + Track B (`O.coldmap` stackmaps across `amd64`/`arm64`, C++ `paal_hir_deopt_vm` v2 compact mini-VM, full HIR lowering, and Vault cross-process relocation)** implemented, lint/type-checked (`mypy` 0 issues across 823 files), ASan-verified (0 reports), benchmarked across all 20 workloads, and soaked across all 111 CPython 3.15.3t stdlib modules × 5 rounds (0 differing).
>
> **Headline Results (Baseline `0b49553` → Final v2, CPython 3.15.3t PGO+LTO, `amd64` Linux):**
> - **18 `real` workloads:** Executable code **`-32.4%`** (`25.7 MB → 17.4 MB`), cold code **`-47.1%`** (`17.4 MB → 9.2 MB`), hot code **`-1.8%`**, `fl` **`-44.4%`**, `ub` **`-46.4%`**, allocated `CodeMemory` **`-26.6%`**, net `Exec + DeoptTable` **`-6.9%`** (`25.7 MB → 24.0 MB`).
> - **`self_accel_qbe`:** Executable code **`-47.1%`** (`22.8 MB → 12.1 MB`, `48.4× → 24.6×` BC), cold code **`-62.0%`** (`17.7 MB → 6.7 MB`), `fl` **`-62.6%`**, `ub` **`-64.5%`**, allocated `CodeMemory` **`-39.5%`**, net `Exec + DeoptTable` **`-16.4%`**, end-to-end wall time **`-16.6%` faster** (`337s → 281s`).
> - **`self_accel_hir`:** Executable code **`-35.6%`** (Tier-2 **`-42.3%`**, `33.1× → 22.0×` BC, while compiling +155 more functions that now fit under size caps), cold code **`-53.4%`** (`25.6 MB → 11.9 MB`, dropping below 50% of `.text`), `fl` **`-54.4%`**, `ub` **`-61.3%`**, allocated `CodeMemory` **`-30.8%`**, net `Exec + DeoptTable` **`-10.9%`**, end-to-end wall time **`-18.0%` faster** (`596s → 489s`).
> - **Hot-path performance (`bench real`):** **0.50× geomean** (`2.00×` faster than CPython 3.15.3t PGO+LTO; `0.26×` `minitui`, `0.35×` `goyaml`, `0.36×` `btreemap`, `0.39×` `minitui_pdcmark`, `0.41×` `sql_render`), zero hot-path regressions.

---

## 1. Baseline Cold-Code Survey (`0b49553`, CPython 3.15.3t PGO+LTO, `amd64` Linux)

Measured read-only across all 18 default `hirbench real` workloads (excluding `astvm`) plus both self-acceleration suites (`self_accel_qbe`: 43 `.ssa.xz` jitcases; `self_accel_hir`: 40 PAAL targets end-to-end), with exact per-block byte accounting (`hot + cold == len(machine)`, 0 unmapped cold bytes, 0 errors):

| Suite | Active Funcs (T2/T1) | Bytecode | Active Total | Active Hot | Active Cold | **Cold %** (T2 / T1) | ×BC | `fl` + `ub` (Cold %) | Allocated `CodeMemory` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **18 `real` workloads** | 2,545 (1,929/616) | 694.4 KB | **25,750 KB** | 8,360 KB | **17,390 KB** | **67.5%** (69.6% / 29.6%) | **37.1×** | 2,934 KB `fl` (70.4%) + 295 KB `ub` (76.2%) | 55,528 KB (2.16×) |
| **`self_accel_qbe`** | 680 (640/40) | 472.0 KB | **22,836 KB** | 5,182 KB | **17,654 KB** | **77.3%** (77.9% / 34.4%) | **48.4×** | 3,837 KB `fl` (82.5%) + 1,527 KB `ub` (84.4%) | 42,351 KB (1.85×) |
| **`self_accel_hir`** | 1,233 (1,029/204) | 1,173.0 KB | **38,816 KB** | 13,239 KB | **25,577 KB** | **65.9%** (70.3% / 33.3%) | **33.1×** | 2,856 KB `fl` (77.9%) + 1,122 KB `ub` (82.4%) | 62,650 KB (1.61×) |

### Baseline Cold-Code Breakdown

| Category | 18 `real` | `self_accel_qbe` | `self_accel_hir` |
|---|---:|---:|---:|
| `qbe_rega_edge` (43–52% `pm_reload`, 28–30% `cold_spill+pm`, 15–25% `pm_reg_only`) | **6,775 KB (39.0%)** | **5,773 KB (32.7%)** | **9,076 KB (35.5%)** |
| Direct deopt / leave / spliced-resume / release-deopt bodies | **5,191 KB (29.8%)** | **7,472 KB (42.3%)** | **9,559 KB (37.4%)** |
| `inbody_release_nofin` (8-block inline float freelist on every `Release`) | **2,910 KB (16.7%)** | **1,407 KB (8.0%)** | **2,634 KB (10.3%)** |
| `inbody_op_slow` (`BackEdge`, `CheckBreaker`, `StoreField`, `ReadGlobal`, etc.) | **1,487 KB (8.6%)** | **2,188 KB (12.4%)** | **2,919 KB (11.4%)** |
| `cpy_refcount_slow` (+ 3.5× larger `qbe_rega_edge` into it!) | 402 KB (2.3%) | 335 KB (1.9%) | 740 KB (2.9%) |
| `miss_profile_tramp` (+ 2–3× larger `qbe_rega_edge` into it!) | 192 KB (1.1%) | 352 KB (2.0%) | 299 KB (1.2%) |
| Other (`exc_handler`, `exc_error_exit`, `oom`, `prologue_cold`) | 433 KB (2.5%) | 127 KB (0.7%) | 350 KB (1.4%) |

---

## 2. Architecture & Implementation

All architectural boundaries were strictly preserved:
- **`paal/qbe/`** remains **100% HIR-unaware**, independently usable, and **100% backwards-compatible** with upstream O.G. QBE IL (0 changes across all upstream `golden/asm/` and `golden/stages/` goldens).
- **`paal/asm/`**, **`paal/rote/`**, and **`paal/utils/dataclasses/`** required **zero edits**.
- Full **`amd64` + `arm64`** parity (`amd64_sysv`, `amd64_apple`, `arm64`, `arm64_apple`, with byte-for-byte `emitfn == asmemitfn` equivalence) and full **Vault** cross-process relocation.

### Track A — Surgical Non-Mini-VM Wins

- **A1 — Gate inline `try_close_float_freelist_inline` in `_emit_close_if_nofin` (`paal/hir/lowering/mirlowering.py`):**
  `ll_close_sr_if_nofin` (`paal/llpy/lib/containers.py`) already handles `_try_push_freelist_zero` for both `int` and `float`. Gated the 8-block inline float freelist sequence strictly on `op.args[0].type is float`, shrinking `inbody_release_nofin` by **-74.4%** across the 18 `real` workloads.
- **A2 — Generic QBE `.cold`-edge optimizations (`paal/qbe/rega.py`, 100% HIR-agnostic):**
  Gated strictly on `.cold` targets (so upstream O.G. QBE output is untouched):
  1. Hoist unanimous `cold_spills` stores into multi-pred `.cold` targets when every pred holds `tid` in the same register.
  2. Hoist unanimous `RSLOT` reloads (`pm_reload`) into multi-pred `.cold` targets when every pred has `t` spilled (`x == -1`).
  3. Inline single-predecessor `.cold` edge blocks (`s.npred == 1`, `b.s1 is not b.s2`, `s is not fn.start`) directly onto `s.ins`, eliminating edge blocks and their trailing `jmp s`.
- **A3 — Fast-path `BackEdge` periodic check (`paal/hir/lowering/loops.py`):**
  Advances QSBR and checks monitoring via `paal_check_periodic_no_python` before flushing the frame, only entering the full frame-flush + `paal_check_periodic` path when a signal/event/monitoring hook is actually pending.
- **A4 — Complete `md['code_bytes']` reporting (`paal/hir/runtime/compiling.py`, `paal/hir/vault/loader.py`):**
  Reports full `total_sz` (normal + frameless + unboxed) alongside `md['deopt_table_bytes']`.

### Track B — Generic QBE Stackmaps + C++ Deopt Mini-VM

#### B1 — Generic QBE/MIR `O.coldmap` Stackmap Primitive (`paal/qbe/`, `paal/mir/`)
- Added `O.coldmap` (`coldexit` terminating and `coldmap` resuming) across QBE's full pipeline (`ops.py`, `il.py`, `parse.py`, `build.py`, `dump.py`, `ssa.py`, `alias.py`, `load.py`, `gvn.py`, `gcm.py`, `ifopt.py`, `remat.py`, `abi.py`, `live.py`, `spill.py`, `rega.py`, `stack.py`, `emit.py`, `asmemit.py`, `{amd64,arm64}/{isel,emit,asmemit,sysv,abi,pair}.py`) and MIR (`nodes.py`, `builder.py`, `render.py`, `backend.py`, `textstage.py`, `asan.py`, `tsan.py`).
- **Any-location operands:** Observed values are kept live through `live`/`spill`/`stack.reuse_slots` with **zero register demand** — eliminating `pm_reload` and `cold_spill` edge shuffles for site-only uses.
- **Physical location kinds (`StackMapLoc`):**
  - `LOC_REG = 0` (QBE register index in `reg_save[]`)
  - `LOC_SLOT = 1` (signed byte offset from `fp` = `rbp` / `x29`, dereferenced at width `KW`/`KS` vs `KL`/`KD`)
  - `LOC_CONST = 2` (compile-time constant)
  - `LOC_UNDEF = 3` (dead/undefined)
  - `LOC_SLOT_ADDR = 4` (address `fp + off` of a fast-local `alloc4`/`alloc8`/`alloc16` stack buffer, e.g. `_array_lock_buf`, `_array_cache_buf`, sliced `_viter_idx`)
- **Compact per-site stub + shared trampoline:**
  - Each terminating site emits just 2 instructions (`amd64`: `movl $site_id, -8(%rsp); jmp .Lcm<N>`; `arm64`: `mov w17, #site_id; b .Lcm<N>`) with dead terminators (`J.ret0` / merged `J.jmp`) skipped; each resuming site emits `movl $site_id, -16(%rsp); callq .Lcm<N>` / `mov w17, #site_id; bl .Lcm<N>`.
  - Sites sharing `(handler, ctx, is_ret, indirect_flags)` share **one** per-function trampoline that saves live GPRs (and FPRs only if any site sharing that trampoline observes a live FP reg) into `reg_save[]`, loads `ctx` and `handler` (supporting both direct immediates and PIC `$__pt + off` indirect loads for Vault), calls `handler(ctx, fp, reg_save, site_id)`, and either runs the full callee-saved function epilogue (`is_ret=True`) or returns to the call site (`is_ret=False`).
  - Forces a frame pointer (`rbp` / `x29`) whenever `fn.cold_sites` is non-empty, and guarantees `emitfn == asmemitfn` byte-for-byte across all 4 targets (`amd64_sysv`, `amd64_apple`, `arm64`, `arm64_apple`).

#### B2 — C++ Deopt Mini-VM (`paal/_rt/deopt_vm.cc`, `paal/_rt/words.cc`)
- Implemented `uint64_t paal_hir_deopt_vm(const void *table_ptr, const uint8_t *fp, const uint64_t *reg_save, uint32_t site_id)` in C++20 (`-Wall -Wextra -Werror`, 0 warnings), backed by `_rt.RawWords` (`write_bytes`/`read_bytes` added with overflow-safe bounds checks; zero-copy `adopt_clean()` preserves scratch-thread clean-heap guarantees).
- **Compact v2 binary table format (`DEOPT_MAGIC = "PDVM"`, `DEOPT_VERSION = 2`):**
  - `PaalDeoptHeader` (48 bytes): magic, version, counts, section offsets, plus `wide_off` (Vault inline) / `wide_ptr` (non-Vault overflow).
  - `consts[]` (8 bytes/entry): **every pointer lives exclusively here** so Vault relocates `consts[]` on load and serializes `sites[]`, `locs[]`, and `code[]` verbatim.
  - `PaalDeoptSite` (12 bytes/site): `loc_start: u32, code_off: u32, n_locs: u16, n_temps: u16`.
  - `PaalDeoptLoc` (4 bytes/loc — **4× smaller than uncompressed 16B locs**): packed `uint32_t` with `cls:2 | kind:3 | sval:s27` (`±64 MB` signed offsets/immediates), spilling rare >27-bit QBE-folded constants (0.08% of locs) to `PAAL_LOC_CONST_WIDE = 5` backed by `wide_consts[]`.
  - `code[]` bytecode: 16-bit `ValRef` (`LOC`, `CONST`, `CONST_BORROW`, `TEMP`, `LOCAL`, `LOCAL_BORROW`, `SPECIAL` including distinct `SPEC_NULL = 0` vs `SPEC_SR_NULL = PyStackRef_NULL.bits`, `DEREF_LOC`), compact 3-byte `OP_SET_CTX_012`/`OP_SET_CTX_FL0`, bytecode deduplication across sites, boxing (`OP_BOX_{INT,FLOAT,BOOL}`), local flushing (`OP_FLUSH_LOCAL_{INT,FLOAT,SR}` with reuse-if-equal matching `ll_local_*`), frame stores & SP/IP setup, virtual object materialization (`OP_MAT_{TUPLE,LIST,DICT,BOUND_METHOD,RECORD_ALLOC,RECORD_CTOR}`), `OP_XCLOSE`/`OP_XCLOSE_MANY`/`OP_CLOSE_SLOTS`/`OP_XCLOSE_PTR`, `OP_UNLOCK_ARRAYS` (`PyMutex_Unlock`), `OP_REFILL_GLOBAL`, `OP_CHECK_FRAME_OR_DEPS` (`__ATOMIC_ACQUIRE`), `OP_INC_PY_REC_DEPTH`, `OP_CALL_HELPER` (0–6 args, `OOM_FATAL`, `WRAP_SR_STEAL`), `OP_NOTE_RESUME`, `OP_RERUN_CALL` (all 13 `not callee.done` shapes), `OP_PUSH_CALLEE_FRAME`, `OP_FINISH_PUSHED`, `OP_LEAVE_CALLEE`, and `OP_FL_PUSH_DEOPT`.

#### B3 — HIR Lowering & Vault Relocation (`paal/hir/lowering/{deoptvm,deoptemit,mirlowering,resuming,frameless}.py`, `paal/hir/runtime/{compiling,engine}.py`, `paal/hir/vault/`)
- `DeoptEmitter` (`deoptemit.py`) emits compact mini-VM bytecode for all 6 cold-exit families: framed top-level leaves, miss-profiling targets (folded directly into the leave site — eliminating `_miss_tramps`), quiet/non-quiet/compact-first-tier `Release` slow paths, spliced callee resuming exits (both `not callee.done` rerun and pushed-frame chains), and frameless/unboxed/coro-sync resume exits.
- Preloads read-only `alloc8` virtual-iterator & frameless local slots via `b.load` before `ColdExit`/`ColdCall` so QBE `promote()` keeps hot loop counters in SSA registers.
- Keeps `deopt_table` (and optional `wide_raw_words`) pinned in `_native_keepalive(md)` (`engine.py`) and `fl_keep`/`ub_keep` (`compiling.py`), with zero-copy `RawWords.adopt_clean()` across scratch compile threads.
- **Vault (`CACHE_FORMAT_VERSION = 8`):** Added `DeoptTableSpec`, `DeoptTableSlot`, and `RawU64Slot` (`artifact.py`); rewrote `ColdCall`/`ColdExit` to PIC `$__pt` indirect loads (`reloc.py`); fail-closed audited every `ConstEntry` in `deopt_table.const_entries` against `addr_map` and `/proc/self/maps`; transported stackmaps over `RelocWorkerPool` (`worker.py`, verified bit-identical on both `amd64` and `arm64`); materialized live `RawWords` tables on load via `DeoptTableBuilder.materialize_raw_words` (`loader.py`).

---

## 3. Before → After Results (Final v2)

### 3.1 Suite-Level Summary (20 Workloads: 18 `real` + `self_accel_qbe` + `self_accel_hir`)

| Suite | Metric | Baseline (`0b49553`) | Final (Track A + B v2) | Delta |
|---|---|---:|---:|---:|
| **18 `real` workloads** | Active Exec Total (×BC) | 25,742 KB (37.1×) | **17,399 KB (25.1×)** | **-32.4%** |
| (2,545 funcs, 694.4 KB BC) | Active Hot / Cold (Cold %) | 8,357 KB / 17,385 KB (67.5%) | **8,203 KB / 9,196 KB (52.9%)** | **-1.8% / -47.1%** |
| | `fl` / `ub` Exec | 2,934 KB / 295 KB | **1,630 KB / 158 KB** | **-44.4% / -46.4%** |
| | Allocated `CodeMemory` | 55,487 KB | **40,751 KB** | **-26.6%** |
| | Active DeoptTable (non-exec) | 0 KB | 6,568 KB | — |
| | **Net `Exec + DeoptTable`** | 25,742 KB | **23,967 KB** | **-6.9%** |
| **`self_accel_qbe`** | Active Exec Total (×BC) | 22,836 KB (48.4×) | **12,084 KB (24.6×)** | **-47.1%** |
| (680 → 682 funcs) | Active Hot / Cold (Cold %) | 5,182 KB / 17,654 KB (77.3%) | **5,368 KB / 6,716 KB (55.6%)** | +3.6% / **-62.0%** |
| | `fl` / `ub` Exec | 3,837 KB / 1,527 KB | **1,433 KB / 542 KB** | **-62.6% / -64.5%** |
| | Allocated `CodeMemory` | 42,351 KB | **25,639 KB** | **-39.5%** |
| | Active DeoptTable (non-exec) | 0 KB | 7,016 KB | — |
| | **Net `Exec + DeoptTable`** | 22,836 KB | **19,099 KB** | **-16.4%** |
| | End-to-end wall time | 337.4 s | **281.3 s** | **-16.6% faster** |
| **`self_accel_hir`** | Active Exec Total (×BC) | 38,816 KB (33.1×) | **24,995 KB (22.0×)** | **-35.6%** (T2 **-42.3%**) |
| (1,233 → 1,388 funcs) | Active Hot / Cold (Cold %) | 13,239 KB / 25,577 KB (65.9%) | **13,076 KB / 11,919 KB (47.7%)** | **-1.2% / -53.4%** |
| | `fl` / `ub` Exec | 2,856 KB / 1,122 KB | **1,304 KB / 434 KB** | **-54.4% / -61.3%** |
| | Allocated `CodeMemory` | 62,651 KB | **43,375 KB** | **-30.8%** |
| | Active DeoptTable (non-exec) | 0 KB | 9,609 KB | — |
| | **Net `Exec + DeoptTable`** | 38,816 KB | **34,604 KB** | **-10.9%** |
| | End-to-end wall time | 595.5 s | **488.5 s** | **-18.0% faster** |

### 3.2 Per-Workload Code Size Breakdown (18 `real` Workloads)

| Workload | Baseline Exec | Final Exec (Δ) | Cold Exec (Before → After) | Hot Δ | DeoptTable | Net `Exec + Table` (Δ) |
|---|---:|---:|---:|---:|---:|---:|
| `abnf` | 345.5 KB | 258.7 KB (-25.1%) | 218.6 KB → 129.8 KB (-40.6%) | +1.6% | 80.5 KB | 339.2 KB (-1.8%) |
| `btreemap` | 613.7 KB | 362.1 KB (-41.0%) | 442.6 KB → 196.4 KB (-55.6%) | -3.2% | 173.1 KB | 535.2 KB (-12.8%) |
| `btreeseq` | 347.9 KB | 251.3 KB (-27.8%) | 224.6 KB → 127.8 KB (-43.1%) | +0.1% | 89.6 KB | 340.9 KB (-2.0%) |
| `cbor` | 401.1 KB | 293.1 KB (-26.9%) | 244.7 KB → 142.0 KB (-42.0%) | -3.4% | 102.8 KB | 395.9 KB (-1.3%) |
| `dataclasses` | 163.1 KB | 129.1 KB (-20.8%) | 93.4 KB → 60.3 KB (-35.4%) | -1.3% | 36.7 KB | 165.8 KB (+1.6%) |
| `docwrap` | 691.7 KB | 503.8 KB (-27.2%) | 448.8 KB → 260.8 KB (-41.9%) | +0.1% | 162.9 KB | 666.8 KB (-3.6%) |
| `goyaml` | 4,812.7 KB | 3,089.6 KB (-35.8%) | 3,422.6 KB → 1,746.0 KB (-49.0%) | -3.4% | 1,344.4 KB | 4,434.0 KB (-7.9%) |
| `http_ping` | 3,209.2 KB | 2,164.9 KB (-32.5%) | 2,196.8 KB → 1,162.7 KB (-47.1%) | -1.0% | 867.5 KB | 3,032.4 KB (-5.5%) |
| `http_sha1` | 4,190.1 KB | 3,026.4 KB (-27.8%) | 2,670.4 KB → 1,516.2 KB (-43.2%) | -0.6% | 977.3 KB | 4,003.7 KB (-4.4%) |
| `jmespath` | 415.4 KB | 288.4 KB (-30.6%) | 265.7 KB → 145.8 KB (-45.1%) | -4.8% | 99.9 KB | 388.3 KB (-6.5%) |
| `jq` | 523.2 KB | 406.0 KB (-22.4%) | 310.2 KB → 194.8 KB (-37.2%) | -0.9% | 104.4 KB | 510.4 KB (-2.4%) |
| `json_stream` | 963.5 KB | 655.1 KB (-32.0%) | 643.6 KB → 348.9 KB (-45.8%) | -4.3% | 219.3 KB | 874.4 KB (-9.3%) |
| `marshal` | 504.0 KB | 368.9 KB (-26.8%) | 322.8 KB → 189.4 KB (-41.3%) | -0.9% | 138.6 KB | 507.6 KB (+0.7%) |
| `minitui` | 2,673.5 KB | 1,604.8 KB (-40.0%) | 1,898.2 KB → 842.8 KB (-55.6%) | -1.7% | 751.8 KB | 2,356.6 KB (-11.9%) |
| `minitui_pdcmark` | 2,830.4 KB | 1,767.3 KB (-37.6%) | 2,021.4 KB → 980.3 KB (-51.5%) | -2.7% | 705.1 KB | 2,472.4 KB (-12.6%) |
| `qr` | 644.1 KB | 468.9 KB (-27.2%) | 400.1 KB → 227.9 KB (-43.0%) | -1.2% | 155.0 KB | 623.9 KB (-3.1%) |
| `reflect` | 1,614.9 KB | 1,188.2 KB (-26.4%) | 1,031.9 KB → 611.9 KB (-40.7%) | -1.1% | 358.2 KB | 1,546.4 KB (-4.2%) |
| `sql_render` | 797.8 KB | 572.1 KB (-28.3%) | 528.7 KB → 312.0 KB (-41.0%) | -3.4% | 201.0 KB | 773.0 KB (-3.1%) |

### 3.3 Cold Category Reduction (18 `real` Workloads)

- `qbe_rega_edge`: `6,699 KB → 527 KB` (**-92.1%**; combined `qbe_rega_edge + inbody_op_slow + cpy_refcount_slow`: `8,625 KB → 5,332 KB`, **-38.2%** after A2 inlined single-pred edges into their cold targets)
- `miss_profile_tramp`: `198 KB → 0 KB` (**-100.0%**)
- `spliced_push_finish`: `850 KB → 55 KB` (**-93.5%**)
- `fl_leave`: `560 KB → 84 KB` (**-85.0%**)
- `spliced_rerun`: `919 KB → 195 KB` (**-78.8%**)
- `inbody_release_nofin`: `2,877 KB → 737 KB` (**-74.4%**)
- `framed_leave`: `1,298 KB → 487 KB` (**-62.5%**)
- `inbody_release_deopt`: `1,298 KB → 569 KB` (**-56.1%**)
- `coldmap_tramp`: `0 KB → 632 KB` (shared per-function register-saving trampolines)

### 3.4 Largest Functions Shrinkage (`self_accel_*`)

- `Lowerer._lower_body`: `676.8 KB → 333.0 KB` (**-50.8%**)
- `_Amd64SysvAbi._selcall`: `408.0 KB → 197.0 KB` (**-51.7%**)
- `_Spill.spill`: `395.4 KB → 230.7 KB` (**-41.7%**)
- `sink_cold_spills`: `345.1 KB → 216.8 KB` (**-37.2%**)
- `ForwardLoads._forward_mutable`: `533.3 KB → 340.7 KB` (**-36.1%**)
- `_coalesce`: `263.0 KB → 181.2 KB` (**-31.1%**)

### 3.5 Hot-Path Performance (`python -m paal.tools.bench real`, CPython 3.15.3t PGO+LTO)

| Workload | `ceval` (ns) | `hir` (ns) | `hir/ceval` |
|---|---:|---:|---:|
| `minitui` | 22,227,717 | 5,670,084 | **0.26×** |
| `goyaml` | 30,861,432 | 10,729,600 | **0.35×** |
| `btreemap` | 8,007,762 | 2,867,095 | **0.36×** |
| `minitui_pdcmark` | 80,835,753 | 31,504,863 | **0.39×** |
| `sql_render` | 5,029,437 | 2,081,440 | **0.41×** |
| `marshal` | 4,650,655 | 2,016,055 | **0.43×** |
| `reflect` | 1,301,017 | 596,199 | **0.46×** |
| `jq` | 11,865,677 | 5,733,593 | **0.48×** |
| `cbor` | 5,301,012 | 2,601,840 | **0.49×** |
| `dataclasses` / `btreeseq` / `qr` | — | — | **0.50×** |
| `json_stream` / `docwrap` / `http_ping` | — | — | **0.62×–0.63×** |
| `abnf` / `jmespath` / `http_sha1` | — | — | **0.78×–0.90×** |

---

## 4. Verification Matrix

| Check | Command / Scope | Result |
|---|---|---|
| C++20 `_rt` Build | `PAAL_BUILD_JOBS=32 python setup.py build_ext --inplace` (`-Wall -Wextra -Werror`) | **0 warnings, 0 errors** (`tsan=False, asan=False`) |
| Lint & Type Check | `make fix && make check` (`fixdocstrings`, `flake8`, `ruff`, `mypy`) | **0 issues across 823 source files** |
| QBE / MIR / ASM / CPY / ROTE | `pytest -n 32 paal/{qbe,mir,asm,cpy,rote}/tests/` (excl. 2 pre-existing dataclass-slot tests) + updated `.cold` `jitcases` goldens | **100% passed** (0 upstream `golden/{asm,stages}/` changes; all 11 changed `.cold` `jitcases` strictly shrank `-4` to `-142` lines) |
| Generic `O.coldmap` & Deopt Mini-VM | `paal/qbe/tests/test_coldmap.py`, `paal/mir/tests/test_coldmap.py`, `paal/hir/tests/test_deopt_vm.py` | **30 / 30 passed** (4-target `emitfn == asmemitfn`, `LOC_SLOT_ADDR`, `LOC_CONST_WIDE` non-Vault & Vault, native execution) |
| Full HIR Refcount Suite | `pytest -n 32 --hir-refs 8 paal/hir/tests/ paal/tests/test_{signal_after_call,generator_pending_signal,comments,records}.py` | **830 / 830 passed** (0 refcount leaks) + v2 147-test `--hir-refs 8` re-verification |
| Full Vault Suite | `pytest -n 32 paal/hir/vault/tests/` | **46 / 46 passed** (`arm64` cross-arch, `RelocWorkerPool` bit-identical `deopt_table`, post-reload deopts, zero refcount leaks) |
| Architecture & Clean-Heap | `test_independence.py`, `test_cross_arch.py` (`hir`/`cpy`/`rote`), `test_clean.py`, `test_compile_workers.py`, `test_self_accel.py` | **100% passed** (0 scratch-segment leaks, 0 freelist contamination) |
| Hookless HIR & Full Repo | `pytest -n 32 paal/tests --engine hir --hookless` + `pytest --skip-backends -n 32 paal` | **538 / 538** hookless passed; **2,314 / 2,314** non-backend passed (`test_meeting_bodies.py:139` verified isolated) |
| Isolated AddressSanitizer | `/tmp/paal-asan-run` (`3.15.3t-asan`, `ASAN_OPTIONS=detect_leaks=0:log_path=...`): `mir/tests/test_asan.py`, `tests/test_asan.py`, `tests/test_tsan.py`, `mir/tests/test_coldmap.py`, `hir/tests/test_deopt_vm.py`, `vault/tests/test_soundness.py` | **0 ASan reports** across all runs (`/tmp/paal-asan-*` cleaned up; repo `_rt` untouched) |
| Stdlib Differential Soak | `python -m paal.tools.soak --engine hir --full --direct-entries --rounds 5 --jobs 16 --compile-workers 0` | **111 / 111 modules, 0 differing** (8 known, 19.8 min) |
| MT Deopt Endurance & RSS Soak | 8 threads × 5,000 mixed hot/framed/frameless/spliced-deopt + global-mutation iterations | **0 errors**, flat RSS (`92.1 → 101.2 MB`, +9.1 MB) |

---

## 5. Future Cold-Code Opportunities

With deopt exits, `qbe_rega_edge`, and `inbody_release_nofin` largely eliminated, the remaining cold code across the 18 `real` workloads is now dominated by two clear targets for future work:
1. **`inbody_op_slow` (2,973 KB) & `cpy_refcount_slow` (1,832 KB):** Slow-path calls inside the body (`BackEdge`, `CheckBreaker`, `StoreField`, `ReadGlobal`, and `cpy/expand.py` refcount cold calls) still clobber caller-saved registers across cold-block calls. Teaching resuming `O.coldmap` trampolines (or a preserve-all cold-call convention in QBE) to restore caller-saved registers inside the shared trampoline would eliminate the remaining register save/restore traffic around resuming cold calls (`Release` slow paths, `cpy_refcount_slow`, and `inbody_op_slow`).
2. **Shared per-process / cross-function trampolines:** `coldmap_tramp` is currently 632 KB across 2,545 functions (1–2 ~130-byte trampolines per function). For non-Vault code (or via a single fixed runtime stub), jumping to one process-wide register-save stub could eliminate most of those per-function trampolines.
