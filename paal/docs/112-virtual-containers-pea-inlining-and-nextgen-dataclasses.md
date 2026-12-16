# 112 - Virtual Mutable Containers, PEA-Aware Inlining, and Next-Gen Pure-Python Dataclass Layouts

> **Status:** Complete, soaked, and committed (`0bd4720`: 35 files changed, `+10,291 / -2,788`; **0 changes to `paal/utils/dataclasses/`**, **0 changes to `paal/_rt/`**, `H(...)` helper count remains 29).
>
> **Summary Outcome:** Modularized `pea/analysis.py` into `analysis.py`, `stepping.py`, and `finalize.py`; extended CFG-wide Partial Escape Analysis (PEA) to virtual mutable `BuildList`, `BuildEmptyDict`/`BuildDict`, and `**kwargs`/`DICT_MERGE`; landed PEA-aware virtual-argument inlining, non-null receiver tracking, and spliced cold-branch attribution; built a durable 26-layout pure-Python next-gen dataclass benchmark suite (`paal/tools/bench_dc_next.py`) and landed five general HIR optimizations (including loop-hoisted `ArrayBuf('ba')` for `struct` ops on `bytearray`); and hardened PEA against nine real soundness bugs uncovered by `hirbench real`, `--hir-refs 8`, and a 5-round 111-module stdlib soak. QBE self-acceleration reached a new record (`amd64` **`2.762 s` min / `2.772 s` post-fix = `6.81x` vs `18.874 s` ceval**, settled 2 kHz SIGPROF **`2.689 s` = `7.02x`**, `_PyEval_EvalFrameDefault` down from `2.12%` to **`0.07%`**), 18-benchmark `pyperformance` improved to **`0.911x` geomean vs Layer 6 (+9.8%)**, `hirbench real` reached **`0.456x` geomean (`2.19x`)**, and a 100% pure-Python `PackedByteArrayVec` layout beat `no_gc` + arena on synthetic QBE (`4.909 ms` vs `6.578 ms`, `-83.4%` GC objects, lowest GC pause).

---

## 1. Track 0 — `astvm` `hirbench real` Diagnosis

The newly added `astvm` workload in `hirbench real` took ~19 minutes end-to-end. Profiling (`prof_astvm.py`, `prof_astvm_reasons.py`, `prof_astvm_qbe.py`) established that there is no quadratic or pathological bug in HIR: **82.4%** of compile time was linear QBE `assemble` work spread across 462 functions, dominated by giant ~13 KB AST evaluator/dispatcher functions.

Rather than watering down the stress test, `astvm` was excluded from the default `hirbench real` sweep via `DEFAULT_EXCLUDED_REAL_WORKLOADS = frozenset({'astvm'})` in `paal/tools/bench_real/registry.py` (wired in `paal/tools/bench.py` and `paal/tools/bench_real/__init__.py`). It remains directly runnable on demand via `python -m paal.tools.bench real astvm` and continues to run under pytest (`test_bench_real.py`).

---

## 2. Track 1 — PEA Modularization & Virtual Mutable Containers

### 2.1 Splitting `paal/hir/passes/escape/pea/`

Before adding mutable container descriptors, the 4,417-line `pea/analysis.py` from `docs/110` was split into three cohesive modules with clear responsibilities:

```text
paal/hir/passes/escape/pea/
  __init__.py     (23 L)   run_partial_escape_analysis entry point
  model.py       (503 L)   ObjectDesc hierarchy (AllocDesc, RecordDesc, TupleDesc, ListDesc, DictDesc) & abstract state
  effects.py     (192 L)   Pure declarative effect records (PeaPlan)
  analysis.py  (2,370 L)   Forward RPO driver, CFG merges, natural-loop fixpoint & multi-round re-analysis
  stepping.py  (2,330 L)   Per-op abstract stepping, query/mutation folding, materialization & snapshots
  finalize.py    (893 L)   Profitability filter, bidirectional merge coupling & universal VId abort fixpoint
  commit.py    (2,145 L)   Transactional 6-stage graph committer & compositional linear SSA refcount closure
```

### 2.2 Virtual Mutable `BuildList`, `BuildEmptyDict`/`BuildDict`, and `**kwargs`/`DICT_MERGE`

Using the extensible `ObjectDesc` seam established in `docs/110`, PEA now virtualizes mutable `list` and `dict` allocations with zero new C++ runtime helpers (`H(...)` stays at 29):

- **New HIR ops (`paal/hir/ir/ops.py`, `verifying.py`, `lowering/builtins.py`, `lowering/frameless.py`, `lowering/mirlowering.py`):**
  - `BuildDict`: constructs a constant-keyed `dict` literal directly (lifting `BUILD_MAP` / `BUILD_CONST_KEY_MAP` cleanly into PEA).
  - `VirtualList` and `VirtualDict`: cold-state materialization markers (mirroring `VirtualRecord` and `VirtualTuple`) that reconstruct a virtual `list` or `dict` lazily on deopt (`_materialize_vr` in `mirlowering.py`).
- **Descriptors (`pea/model.py`):**
  - **`ListDesc`** (`BuildList`, up to 8 inline elements plus dynamic `ListAppend` / `ListItem` / `StoreListItem` / `ListPop` / `Len` / `Truth` / `Contains` / `GuardType` / `IsSame` folding): models elements as `('l', idx)` slots in `ObjState.fields` and materializes via `BuildList` + tail `ListAppend` only on escaping edges.
  - **`DictDesc`** (`BuildEmptyDict` and `BuildDict`, string/int/constant keys via `DictItem` / `DictGet` / `DictSet` / `DictPop` / `Contains` / `Len` / `Truth` / `GuardType`): preserves exact Python insertion order via `_fields_layout_key`, folds definite hits and definite misses (including unboxed scalar default propagation), and supports virtual `**kwargs` / `DICT_MERGE` forwarding into spliced callees.
- **Initial Track 1 soundness hardening (caught on QBE self-accel & `pyperformance`):**
  - Strip `st.null_markers` from `eff_state.drops` and rewrite already-escaped inner virtuals in `_collect_nested_fields` (`stepping.py`).
  - Enforce loop back-edge `slot_has_real` monotonicity (`_LoopMeta.real_slots`), unaccounted back-edge virtual/nullable local checks, and irreducible loop-entry handling (`has_irred_back`, `vid_def_block` dominance) in `analysis.py`.
  - Dominance-clip `_close_owned_captures`, traverse `VirtualList`/`VirtualDict` operands in `_collect_owned_uses`, skip `Resumed` targets in `edge_closes`, and guard `_owned_on_state` to prevent double-free when an owned stack ref is later stolen by a virtual container (`commit.py`).

---

## 3. Track 2 — PEA-Aware Inlining, Non-Null Receivers & Spliced Cold-Branch Attribution

Fresh pre-Track-2 profiles across QBE self-accel (`amd64` `2.989 s` min / `3.213 s` avg, `2.12%` `_PyEval_EvalFrameDefault`, `_Rega._doblk` taking 145 measured deopts) and `pyperformance` (`0.972x` vs Layer 6) identified three high-ROI general wins:

1. **Non-null receiver tracking (`paal/hir/lifting/tracking.py`, `calls.py`):**
   - Upgraded `CallRules._has_self` to check `not may_be_null(receiver, self._l.state)` (not just statically known `_NEVER_NULL` ops) and preserved `has_self_pre` across `call_out()`.
   - This unlocks `fl_keep_locals=True` and unboxed direct-entry signatures for method calls whose receiver came from `list[i]`, `dict[k]`, or a `Phi`.
2. **Spliced cold-branch attribution (`paal/hir/lowering/resuming.py`, `mirlowering.py`):**
   - Extended `paal_hir_note_resume` emission to pass `(callee_sa, callee.instr.offset)` on `not callee.done` exits too, so cold branches inside spliced helpers attribute deopts back to the callee (allowing the callee to broaden its profile and re-splice rather than detaching the caller).
   - Added `MirLowering.is_forced` so synthetic `Forcing` test builds never pollute a shared callee's live `CodeState.deopt_sites` under `--hir-refs 8`.
   - On QBE `amd64`, this eliminated all 145 measured deopts in `_Rega._doblk` (`145 → 0`) and dropped `_PyEval_EvalFrameDefault` from **`2.12%` to `0.07%`** of settled 2 kHz SIGPROF samples!
3. **PEA-aware virtual-argument inlining (`paal/hir/lifting/inlining.py`):**
   - Added `_is_virtual_arg` detection (unwrapping `Dup` and `Phi`s of virtual allocations), allowing `+1` extra inline depth (to 5) when passing a virtual argument into a helper/method.
   - Computed `live_instrs` excluding `_only_raises` cold error blocks, discounted PEA-elidable field/container ops (`pea_eff_ops`), granted a caller inline-budget bonus for virtual-arg wrappers (`pea_non_escaping_wrapper`, gated on `not callee_has_loop`), and generalized `_try_drop_pure_leaf_resumed` to drop dead `Resumed` joins on tiny guarded constructors and fresh container wrappers.

Track 2 alone moved QBE `amd64` from `2.989 s` (`6.31x`) down to **`2.811 s` min (`6.71x`) / `2.942 s` avg (`6.44x`)**, cut measured deopts by **41%**, and improved `raytrace` from `95.6 ms` to `80.3 ms`.

---

## 4. Track 3 — Next-Gen Pure-Python Dataclass Exploration & Five General HIR Optimizations

### 4.1 Durable Benchmark & HIR-Inspection Suite (`paal/tools/bench_dc_next.py`)

To pave the way for the upcoming `paal/utils/dataclasses/` redesign without modifying `paal/utils/dataclasses/`, we built a 3,238-line durable benchmark and HIR-inspection suite at `paal/tools/bench_dc_next.py` (parity-tested by `paal/tools/tests/test_bench_dc_next.py`). It implements **26 hand-written pure-Python expansions** across 4 realistic workload families plus a retained GC footprint harness:

1. **`ins_vec` (9 layouts, ~4 records/block, modeling QBE `Blk.ins`):** `slot_dc`, `nogc_arena`, `flat_soa`, `flat_soa_idx`, `adaptive_soa`, `dense_vec4_box`, `dense_vec4_flat`, `dense_vec8_flat`, and **`packed_ba_aos`** (`bytearray` + `struct.Struct` C-struct AoS with 2-slot pure-Python view objects).
2. **`tmp_table` (6 layouts, large homogeneous table + random scatter, modeling QBE `Fn.tmp`):** `slot_dc`, `nogc_arena`, `flat_soa_view`, `adaptive_soa_view`, `flat_soa_idx`, and `packed_ba_aos`.
3. **`replace` (6 layouts, immutable updates):** `stdlib_dc_replace`, `kwargs_replace`, `sentinel_replace` (`x is _MISSING`), `with_method`, `positional_copy`, and `inlined_parent_sentinel`.
4. **`synth_qbe` (5 end-to-end synthetic QBE mini-pipelines + retained GC footprint):** `baseline_py`, `current_nogc_arena`, `pure_py_next_sv4`, `pure_py_next_sv8`, and `pure_py_next_packed_ba`.

### 4.2 Five General HIR Compiler Optimizations Unlocked From Layout Inspection

Inspecting the Tier-2 HIR of all 26 layouts surfaced five broadly applicable compiler improvements (zero layout-specific special cases):

- **Opt 3.1 — Disjoint-type `IS_OP` / `IsSame` constant folding (`lifter.py`, `folding.py`):**
  - Fold `IS_OP` comparing unboxed `Rep.INT`/`Rep.FLOAT`/`Rep.BOOL` against a disjoint constant type (e.g., `val is _MISSING` in sentinel-default `replace`) directly to `ConstBool(False)` with zero boxing and zero `Leaf IS_OP`.
  - Fold `IsSame` on disjoint immutable types (`IMMUTABLE_TYPES | {object}`) and fresh unique allocations vs `Const` directly in `FoldConstants`.
- **Opt 3.2 — PEA unboxed-load forwarding, post-capture nofin proofs & multi-round root-abort re-analysis (`pea/{analysis,stepping,finalize,effects,commit}.py`):**
  - Unwrap `st.unboxed_loads` in `_capture_ref_slot` (tracking `stolen_scalar_box_loads` and stripping multi-arg `Release`s in `_cleanup_scalar_box_loads`) and forward unboxed scalars across `DictGet`/`DictPop` definite misses.
  - Treat already-escaped aliases (`ost.kind == 'escaped'`) as real non-virtual `Rep.REF`s in `_capture_ref_slot`.
  - Prove captured fields finalizer-free along unconditional straight-line paths from `alloc_block` (`GuardType(IMMUTABLE & NO_FINALIZER)` or non-nullable scalar unbox clears `dtor_caps` on captured slots like `self._buf`), with stale `dtor_caps` cleanup on `_reset_block` and loop-lifetime `cur_r is desc.alloc_block` termination in `finalize.py`.
  - Run monotonic multi-round root-abort re-analysis in `analyze_graph` so an aborted outer container (`FlatTmpSoa` / `InlinedBlkWithJmp`) never cascades to poison inner view/record virtualization (`FlatTmpView` / `PackedTmpView` / `HandJmp`).
- **Opt 3.3 — Expanded pure-leaf `Resumed` elision (`inlining.py`):**
  - Extend `_try_drop_pure_leaf_resumed` to allow `CallRecord(pure=True)`, `VirtualTuple`/`VirtualEmptyDict`, `DictGet`, `StructPackInto`, and atomic external `StoreField(slot=True, keeps=True)` (size gate `live_instrs <= 96 or eff_ops <= 64`).
- **Opt 3.4 — Generalized loop scalar-local box elision (`hoisting.py`):**
  - Generalized `_elide_range_idx_boxes` into `_elide_loop_scalar_local_boxes`, eliminating `BoxInt`/`BoxFloat -> SwapLocal/StoreLocal` inside non-clobbering loops (capped at `len(hdr_entry.pending) < 16` and `len(header.phis) < 24` to respect `_MAX_NUMBER_LOCALS`).
  - Directly boosted `pyperformance`'s `scimark_fft` (`23.15 ms → 13.47 ms`, **`1.72x` faster**) and `scimark_monte_carlo` (`5.91 ms → 4.41 ms`, **`1.34x` faster**) as well as the `bench_dc_next` loops!
- **Opt 3.5 — Loop-hoisted `ArrayBuf(typecode='ba')` + `ArrayLen` + `ArrayUnlock` for `struct` ops (`ops.py`, `verifying.py`, `hoisting.py`, `builtins.py`, `refcounts.py`):**
  - Extended `ArrayBuf` (`typecode='ba'`), `ArrayLen` (`_BA.ob_size_offset`), and `_attach_array_locks` to hoist `bytearray` buffer pointers, lengths, and critical-section locks (`ob_mutex`) out of loops executing `StructPackInto` / `StructUnpackByteArray` (with `ByteArrayItem`, `ByteArraySlice`, and `StoreByteArrayItem` added to `_ARRAY_LOCK_UNSAFE_OPS` to prevent self-deadlock on aliasing mutexes, and `_emit_array_slow_guard` guarding cold helpers).
  - Extended `OptimizeRefcounts` (`refcounts.py`) with `_try_elim_transfer_dup` and trailing-`Close` support, and extended `hoisting.py` with `_is_borrow_only_for_hoisted_lf` for loop-confined non-owning `VirtualRecord`s — unlocking hoisted `ArrayBuf 'ba'` across all three non-resizing loops in `ins_vec/packed_ba_aos` and `synth_qbe/pure_py_next_packed_ba`.

### 4.3 `bench_dc_next` Before → After Results (All 26/26 Tier 2 `optimizing`, `0` Deopts)

| Group / Layout | `ceval` min | Before Opts 3.1–3.5 | Final After (Opt 3.5) | Opt 3.x Gain | vs `ceval` | `[FL]` |
|---|---:|---:|---:|---:|---:|:---:|
| `ins_vec/slot_dc` | `7.242 ms` | `3.391 ms` | `4.198 ms` | `0.81x` | `1.73x` | Y |
| `ins_vec/nogc_arena` | `16.439 ms` | `4.872 ms` | `5.817 ms` | `0.84x` | `2.83x` | — |
| `ins_vec/flat_soa` | `35.421 ms` | `10.788 ms` | `5.545 ms` | `1.95x` | `6.39x` | — |
| `ins_vec/adaptive_soa` | `29.456 ms` | `10.223 ms` | `5.057 ms` | `2.02x` | `5.83x` | — |
| `ins_vec/dense_vec8_flat` | `33.016 ms` | `10.483 ms` | `4.617 ms` | `2.27x` | `7.15x` | — |
| **`ins_vec/packed_ba_aos`** | `39.301 ms` | `5.676 ms` | **`3.331 ms`** | **`1.70x`** | **`11.80x`** | — |
| `tmp_table/slot_dc` | `8.465 ms` | `3.416 ms` | `3.589 ms` | `0.95x` | `2.36x` | Y |
| `tmp_table/nogc_arena` | `22.399 ms` | `3.788 ms` | `5.055 ms` | `0.75x` | `4.43x` | — |
| **`tmp_table/flat_soa_view`** | `76.777 ms` | `13.705 ms` | **`1.823 ms`** | **`7.52x`** | **`42.11x`** | — |
| `tmp_table/flat_soa_idx` | `21.635 ms` | `2.784 ms` | `1.820 ms` | `1.53x` | `11.89x` | — |
| `tmp_table/adaptive_soa_view` | `51.213 ms` | `3.766 ms` | `3.814 ms` | `0.99x` | `13.43x` | — |
| **`tmp_table/packed_ba_aos`** | `72.394 ms` | `17.522 ms` | **`4.464 ms`** | **`3.92x`** | **`16.22x`** | — |
| `replace/stdlib_dc_replace` | `238.557 ms` | `144.990 ms` | `136.790 ms` | `1.06x` | `1.74x` | — |
| **`replace/kwargs_replace`** | `58.573 ms` | `44.793 ms` | **`0.290 ms`** | **`154.27x`** | **`201.73x`** | **Y** |
| **`replace/sentinel_replace`** | `47.484 ms` | `19.879 ms` | **`0.289 ms`** | **`68.86x`** | **`164.49x`** | **Y** |
| **`replace/with_method`** | `36.266 ms` | `16.375 ms` | **`0.289 ms`** | **`56.70x`** | **`125.58x`** | **Y** |
| **`replace/positional_copy`** | `49.195 ms` | `19.233 ms` | **`0.289 ms`** | **`66.61x`** | **`170.39x`** | **Y** |
| **`replace/inlined_parent_sentinel`** | `95.073 ms` | `42.522 ms` | **`5.455 ms`** | **`7.80x`** | **`17.43x`** | **Y** |
| `synth_qbe/baseline_py` | `20.792 ms` | `8.461 ms` | `4.756 ms` | `1.78x` | `4.37x` | — |
| `synth_qbe/current_nogc_arena` | `27.863 ms` | `5.650 ms` | `6.578 ms` | `0.86x` | `4.24x` | — |
| `synth_qbe/pure_py_next_sv4` | `40.869 ms` | `10.824 ms` | `5.319 ms` | `2.03x` | `7.68x` | — |
| `synth_qbe/pure_py_next_sv8` | `39.937 ms` | `8.976 ms` | `5.165 ms` | `1.74x` | `7.73x` | — |
| **`synth_qbe/pure_py_next_packed_ba`** | `47.537 ms` | `12.546 ms` | **`4.909 ms`** | **`2.56x`** | **`9.68x`** | — |

**Retained GC Footprint (`synth_qbe`):**

| Layout | Retained GC Objects (`Δ`) | GC Reduction vs `baseline_py` | Full `gc.collect()` Pause |
|---|---:|---:|---:|
| `baseline_py` | `18,065` | — | `3.12 ms` |
| `current_nogc_arena` | `1,503` | `-91.7%` | `2.83 ms` |
| `pure_py_next_sv4` | `4,824` | `-73.3%` | `3.33 ms` |
| `pure_py_next_sv8` | `3,305` | `-81.7%` | `3.05 ms` |
| **`pure_py_next_packed_ba`** | **`3,004`** | **`-83.4%`** | **`2.60 ms` (lowest!)** |

### 4.4 Clear Codegen Guidance for Future `paal/utils/dataclasses/`

The numbers establish a clean taxonomy for pure-Python dataclass container codegen with zero C++ special hatches:

1. **Small variable-length record vectors (like `Blk.ins`, mean ~4):** Generate **`PackedByteArrayVec`** (`bytearray` + `struct.Struct` AoS + 2-slot view objects). It beats both `slot_dc` (`1.26x`) and `nogc_arena` (`1.75x`) on runtime, eliminates `83.4%` of GC objects, and produces the lowest full-GC pause (`2.60 ms`) because a single `bytearray` replaces N Python objects per block.
2. **Large flat homogeneous tables (like `Fn.tmp`):** Generate **`FlatSoa`** (`array.array` columns + 2-slot view objects). With PEA view virtualization + hoisted `ArrayBuf`, `flat_soa_view` (`1.823 ms`) ties hand-indexed `flat_soa_idx` (`1.820 ms`) and beats `slot_dc` (`1.97x`) and `nogc_arena` (`2.77x`).
3. **Immutable updates (`dc.replace`):** Generate a sentinel-default `__replace__(self, *, field=_MISSING, ...)` (or `with_*`). Under Opts 3.1–3.3, `kwargs_replace`, `sentinel_replace`, `with_method`, and `positional_copy` all lower to identical frameless unboxed zero-alloc machine code (`0.289–0.290 ms`, **~473x faster** than `dataclasses.replace`).

---

## 5. Real-World Benchmark Results

### 5.1 QBE Self-Acceleration (`bench_nogc_qbe.py`, 43 Cases, 189,867 Lines)

| Run / Stage | `amd64` min (`ex_gc`) | Speedup vs `18.874 s` ceval | `arm64` min | Highlights |
|---|---:|---:|---:|---|
| Pre-Track-2 (post-Track 1) | `2.989 s` | `6.31x` | — | `_Rega._doblk` 145 deopts, `_PyEval_EvalFrameDefault = 2.12%` |
| Post-Track-2 | `2.811 s` (`2.772 s`) | `6.71x` | `3.409 s` | `_Rega._doblk` **0 deopts**, settled warm 8 = `2.683 s` (`7.03x`) |
| Post-Track-3 (Opt 3.5) | **`2.762 s`** (`2.723 s`) | **`6.83x`** (`6.93x` ex-GC) | **`3.064 s`** | Settled 2 kHz SIGPROF warm 12 = **`2.689 s` (`7.02x`)**, `_PyEval_EvalFrameDefault = 0.07%` (6/8,665 samples), `paal_array_get_int/set_int = 0.00%`, `cpy:GC = 0.28%` |
| **Final Post-Fix** | **`2.772 s`** (`2.772 s`) | **`6.81x`** | **`3.199 s`** | `0.0 ms` GC on settled reps, `fl = 334`, `0` errors, `arm64 tot_deopts` down >55% (`5378 → 2232`), exact hashes `21eeda64834480f4` / `729a3467aa677c37` |

### 5.2 18-Workload `pyperformance` (22 Sub-Benchmarks, `hir direct`)

| Sub-Benchmark | Layer 6 (`ms`) | Post-T1 (`ms`) | Post-T2 (`ms`) | Final T3 (`ms`) | `T3 / L6` |
|---|---:|---:|---:|---:|---:|
| **`scimark_sor`** | `2.621` | `1.082` | `1.089` | **`1.086`** | **`0.414x`** (`2.41x` faster) |
| **`scimark_fft`** | `23.152` | `23.528` | `23.784` | **`13.472`** | **`0.582x`** (`1.72x` faster) |
| **`scimark_monte_carlo`** | `5.907` | `8.732` | `5.838` | **`4.409`** | **`0.746x`** (`1.34x` faster) |
| **`scimark_lu`** | `9.213` | `7.010` | `7.017` | **`7.008`** | **`0.761x`** (`1.31x` faster) |
| **`raytrace`** | `109.848` | `95.583` | `80.348` | **`84.051`** | **`0.765x`** (`1.31x` faster) |
| **`float`** | `43.109` | `41.109` | `41.021` | **`39.756`** | **`0.922x`** |
| **`spectral_norm`** | `7.597` | `7.757` | `52.497` | **`7.184`** | **`0.946x`** |
| **`sqlglot_v2_normalize`** | `7.341` | `7.311` | `7.276` | **`7.189`** | **`0.979x`** |
| `fannkuch` | `81.133` | `81.992` | `80.345` | `80.499` | `0.992x` |
| `chaos` | `19.640` | `19.789` | `20.111` | `19.553` | `0.996x` |
| `pyflate` | `266.850` | `269.238` | `267.087` | `266.726` | `1.000x` |
| `go` | `65.882` | `66.918` | `66.804` | `66.171` | `1.004x` |
| `nbody` | `27.293` | `27.726` | `27.693` | `27.560` | `1.010x` |
| `tomli_loads` | `952.683` | `1016.501` | `985.667` | `966.474` | `1.014x` |
| `hexiom` | `2.246` | `2.261` | `2.265` | `2.279` | `1.015x` |
| `meteor_contest` | `97.045` | `97.870` | `98.186` | `98.530` | `1.015x` |
| `nqueens` | `80.460` | `81.687` | `79.809` | `82.195` | `1.022x` |
| `bpe_tokeniser` | `3757.645` | `4039.160` | `3893.914` | `3843.406` | `1.023x` |
| `scimark_sparse_mat_mult` | `0.082` | `0.083` | `0.083` | `0.084` | `1.024x` |
| `richards` | `11.544` | `11.070` | `11.749` | `11.948` | `1.035x` |
| `crypto_pyaes` | `19.225` | `20.090` | `20.687` | `20.559` | `1.069x` |
| `deltablue` | `1.455` | `1.563` | `1.635` | `1.692` | `1.162x` |
| **Geomean (22 sub-benches)** | **`1.000x`** | `0.972x` | `0.946x` | **`0.911x`** | **`+9.8%` faster** |

### 5.3 `hirbench` (`glue`, `glue2`, `real`)

- **`real` (all 18 default apps, `0` errors):** Geomean improved to **`0.456x` (`2.19x` faster than ceval; down from `0.467x` at Track 1)** — `minitui 0.25x`, `goyaml 0.32x`, `minitui_pdcmark 0.35x`, `btreemap 0.36x`, `sql_render 0.39x`, `marshal / jq / reflect 0.41x`, `dataclasses 0.44x`, `btreeseq 0.46x`, `qr 0.49x`, `cbor 0.50x`.
- **`glue` / `glue2` highlights:** `call_chain 0.01x`, `kw_calls 0.02x`, `abc_checks 0.05x`, `slots_dot / type_checks 0.10x`, `bimorphic 0.11x`, `dict_items 0.14x`, `method_sum 0.17x`, `filter_map / fstrings 0.25x`, `dict_get 0.26x`, `try_except 0.27x`, `attr_sum 0.28x`.

---

## 6. Real Soundness Bugs Caught & Fixed During Verification and 5-Round Soak

Running the full test matrix plus a **5-round 111-module `--full --direct-entries` stdlib soak** (which promotes far more functions to Tier 2 than the standard 3-round soak) uncovered **nine real bugs**, all cleanly fixed with permanent regression coverage:

1. **PEA materialization refcount-multiplicity UAF (`hirbench real goyaml` `RecursionError`):**
   - *Cause:* When a virtual `BuildList`/`BuildEmptyDict` had an elided `Dup` alias and later materialized while both original and `Dup` were live (e.g., `StoreField(fresh, owned=True)` stealing the `Dup` while the caller later ran `Release`), `_emit_mat_request` allocated only 1 reference (`refcnt == 1`), causing a use-after-free and list freelist aliasing across sequentially created YAML nodes.
   - *Fix:* Added exact `ObjState.live_refs: set[Value]` tracking across `pea/{model,stepping,analysis}.py` so `materialize_object` aborts (`never_virtual_vids.add(vid)`) whenever multiple live owned references coexist at materialization. Added `test_pea_materialization_multi_owned_alias_no_uaf` (`--hir-refs 8`) in `paal/hir/tests/test_escape.py`.
2. **Conditional `ListAppend` before merge omitting `StoreLocal` (`test_configparser` missing `'NoValue'` / `mini_basic` segfault — caught by 5-round soak):**
   - *Cause:* When `all(k == 'virtual')` failed `_merge_virtual_fields` (e.g., `E = ['A', 'B', 'C']; if flag: E.append('NoValue'); E.sort()`), `analysis.py` called `materialize_on_preds` with `into_locals=()`, marking `post.kind = 'escaped'` without writing `StoreLocal`, so step 4 skipped `StoreLocal` and left the local `NULL` or stale.
   - *Fix:* Refactored `materialize_on_preds` (`stepping.py`) to compute each virtual predecessor's own bound locals (`p_locs`, aborting if any has `live_flag is not None`), materialize into `p_locs`, and update `pst`/`merged` `locals_` and `slot_has_real` consistently.
3. **Entry-merged `SyntheticPhi` at multi-entry loop headers missing back-edges (`test_long::LongTest.slow_format` Tier-2 segfault — caught by 5-round soak):**
   - *Cause:* When a loop header had multiple entry edges (`if x < 0: ...; while x:`), `materialize_on_preds` created a `SyntheticPhi` with only `live_entries` in `sp.incoming`. `commit.py` filled the missing back-edge with `_dummy_for_rep(Rep.REF) == Const(None)`, turning `digits` into `None` after 1 iteration (`list.reverse(None)` segfault).
   - *Fix:* `add_synth_phi` (`analysis.py`) now carries loop-invariant (`not is_loop_phi`) entry-merge phis across every `be in self._loop_meta[blk].back_preds` via self-edge `(be, ph)`, and `commit.py` excludes self-edges from forcing `need_owned_ref`.
4. **One-way `coupled_vids` & stale loop-iteration merge vids (`test_long::LongTest.slow_format` Tier-1 Round-2 PEA segfault — caught by 5-round soak):**
   - *Cause:* On Round 2 of `EscapeAnalysis`, two predecessor `BuildList`s merged into a synthetic `mv_vid` at the loop header. `_reset_block` left superseded loop-iteration `mv_vid`s in `descs` (aliasing `alloc_op`), and `finalize.py` only propagated `coupled_vids` one-way (`src → derived`), so aborting the final `mv_vid` kept the source `BuildList`+`StoreLocal` deleted (`LoadLocal` NULL segfault).
   - *Fix:* Added per-block `block_merge_couplings` cleared cleanly in `_reset_block` (removing superseded synthetic merge vids from `descs`/`folded_vids`/`never_virtual_vids`) and propagated **bidirectionally** in `finalize.py`.
5. **`half_virtual` diamond corruption, dropped `live_flag` & unconditional `StoreLocal` flush (`test_typing::_type_check` swallowing `TypeError` — caught by 5-round soak):**
   - *Cause:* `half_virtual + half_virtual` merges overwrote `merge_block`/`edge_states` with `mval=None`, `locals_` merge dropped `lb.live_flag`, and `stepping.py` called `materialize_object(..., into_locals=(lidx,))` directly inside downstream blocks before `IsInstance`, overwriting real locals (`(Generic, Protocol, ClassVar, Final)`) with `(Generic, Protocol)`.
   - *Fix:* Preserved identical-`merge_block` `half_virtual` diamonds and merged `live_flag` via `_merge_live_flags` (`analysis.py`), guarded conditional `live_flag` locals against unconditional `StoreLocal` (`stepping.py`), and replaced retroactive `_materialize_half_virtual` mutation with clean multi-round `no_half_virtual` rejection in `analyze_graph`.
   - Bugs 2–5 are permanently guarded by `test_pea_edge_mat_locals_loop_phi_and_half_virtual_live_flag` (`--hir-refs 8`) in `paal/hir/tests/test_escape.py`.
6. **`_COLD_BRANCH_MIN_INLINE = 64` broke `test_passes.py::test_wave4`:** Tier-1 callees promote at 16 calls before reaching 64 samples; reverted to `_COLD_BRANCH_MIN = 16` (safe with `not callee.done` attribution; `_Rega._doblk` stays at `0` deopts).
7. **Synthetic `Forcing` builds polluting callee `deopt_sites` (`test_passes.py::test_wave1` `--hir-refs 8`):** Gated spliced callee attribution on `not lo.is_forced` (`mirlowering.py`, `resuming.py`).
8. **`_Analyzer <-> _PeaStepper` cycle keeping `TrackedBlock` alive with GC disabled (`test_lifetime.py`):** Broke the cycle in `analyze_graph`'s `finally:` block (`analysis.py`).
9. **Loop scalar-local box elision exceeding `_MAX_NUMBER_LOCALS` on 70-local loops (`test_pending.py`, `QbeDieError: no more pm slots`):** Capped `_elide_loop_scalar_local_boxes` at `len(hdr_entry.pending) < 16` and `len(header.phis) < 24` (`hoisting.py`).

Additionally, triaged `test.test_iter::test_free_after_iterating` in `--full` soak: proved via `_rt.settle_noted_types(); gc.collect()` (instant reclamation) that it is the exact `noted_types` pending-queue caveat (`SequenceClass.__init__`/`__getitem__` Tier-1 recording notes the local `A` subclass whose `__del__` closes over its iterator) and added it to `KNOWN` in `paal/tools/soak.py`.

---

## 7. Verification Matrix, Extended Soak & Open Notes

### 7.1 Post-Fix Verification Matrix

| Gate | Scope & Configuration | Result |
|---|---|---|
| **Lint & Types** | `make fix && make check` (`fixdocstrings`, `flake8`, `ruff`, `mypy`) | **0 issues across 799 source files** |
| **Compliance Audits** | Repo `_rt` `tsan`/`asan`, `paal/utils/dataclasses/` diff, clean-room audit | `tsan=False, asan=False`, `dataclasses/` untouched, **0 forbidden names** |
| **Optimization Garden** | `pytest -n 8 --hir-refs 8 paal/hir/tests/garden/` (+12 new Garden tests) | **54 / 54 passed** |
| **Core HIR Refcounts** | 12 core HIR test files (`--hir-refs 8`, including new PEA & `struct` tests) | **156 / 156 passed** |
| **Full Non-Backend Suite** | `pytest --skip-backends paal` (+ standalone `test_collections_jit.py`) | **2,282 runnable passed**, 2 skipped, 1 xfailed |
| **Vault Cache Suite** | `paal/hir/vault/tests/` + cross-process Track 1–3 Vault roundtrip (250 shifted type versions) | **46 / 46 passed**; Track 1–3 roundtrip **100% hit rate** (`direct` 87/87, `hookless` 85/85, `preload` 88/88, **0 `load_failures`**) |
| **Hookless Suite** | `pytest -n 8 paal/tests --engine hir --hookless` | **540 passed, 25 skipped, 0 failed** |
| **Backends + Independence** | `qbe/tests`, `mir/tests`, `asm/tests`, `test_independence.py`, `test_lazy_imports.py` | **1,723 passed, 163 skipped** (2 pre-existing upstream `qbe/tests` assertions; see §7.2) |
| **Isolated TSan** | `/tmp/paal-tsan-run` (`tsan=True`): standard suite + verified-Tier-2 Track 1–3 stress (`ArrayBuf 'ba'` vs concurrent `bytearray` resizer + 4-thread virtual containers/spliced deopts) | **14 / 14 + Track 1–3 stress passed, exit 0, 0 TSan reports** |
| **Stdlib Soak (Quick 3r)** | `paal.tools.soak --engine hir` (24 modules, 3 rounds) | **24 / 24, 0 differing** (2 known), 1.8 min |
| **Stdlib Soak (Full 5r Direct)** | `paal.tools.soak --engine hir --full --direct-entries --rounds 5` (111 modules, threshold 1) | **111 / 111, 0 differing** (8 known), 17.8 min |
| **Stdlib Soak (Quick 5r Hookless)** | `paal.tools.soak --engine hir --hookless --direct-entries --rounds 5` (24 modules) | **24 / 24, 0 differing** (1 known), 3.3 min |
| **10-Min MT Endurance & Leak Soak** | 6 threads × 600s: concurrent QBE `amd64`+`arm64` SHA-256 verification, all 13 `bench_dc_next` layouts, adversarial PEA containers/escapes/exceptions, concurrent `ArrayBuf 'ba'` + resize | **986,626,421 ops** (182,368 deterministic QBE compiles), **0.0 MB RSS growth** (`4564.7 MB` flat), **0 errors** |

### 7.2 Pre-Existing Note & Next Steps

- **2 pre-existing upstream `paal/qbe/tests/` failures (left untouched):** `paal/qbe/tests/test_il.py:297-298` and `paal/qbe/tests/test_units.py:106-107` still assert single-underscore `__dataclass_inline_<field>__<subattr>__` slot names from before commit `29b0989` renamed inlined slots in `paal/utils/dataclasses/` to double-underscore `__dataclass_inline__<field>__<subattr>__`.
- **Next step:** Wire the `bench_dc_next.py` codegen targets (`PackedByteArrayVec`, `FlatSoa`, and sentinel-default `__replace__`) into the refactored `paal/utils/dataclasses/` once its core redesign lands, and re-evaluate adopting `PackedByteArrayVec` for `Blk.ins` and `FlatSoa` for `Fn.tmp` on real QBE self-acceleration.
