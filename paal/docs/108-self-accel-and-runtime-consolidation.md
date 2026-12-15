# 108 - Self-Acceleration Layers 1-6, Runtime Structs, Cage Arenas, Collections, Deopt Storms, and CPython 3.15.3

> **Status:** Consolidated retrospective covering `c9405df..6831277` (2026-12-06 through 2026-12-15), bridging
> `106-live-self-acceleration-readiness-and-blockers.md` and `109-pure-python-soa-and-postmortem.md`.
>
> **Sibling docs inside this window (cross-referenced, not duplicated here):**
> - `107-tsan-support.md` (`7fffe9b`, `18cfeaf`, `a5a549d`, 2026-12-10): full JIT/runtime ThreadSanitizer support.
> - `108-paal-asm-performance.md` (`98263ca`, 2026-12-15): `paal/asm` 2.3x-22x encode/decode/text/linker speedup.
>
> **Standing invariants preserved throughout:** `paal/_rt/helpers.cc` `H(...)` helper count remained **29 (`<= 30`)**,
> `paal/rote` kept zero imports of `paal/hir`, `paal/hir/vault` and `paal/viz` remained strictly opt-in/lazy,
> `via_text=False == via_text=True` held on `amd64` and `arm64`, and live CPython heap object headers stayed stock.

---

## 1. Overview & Motivation

Between 2026-12-06 and 2026-12-15, development focused on making `paal`'s own compiler pipeline (`hir`, `mir`, `cpy`,
`qbe`, `asm`) fast enough for self-acceleration **using general-purpose Python, runtime, and JIT mechanisms** rather
than compiler-specific special cases. Every major lever landed in this window was driven by profiling 43 QBE jitcases
(189,867 IL lines), 40 HIR-to-ASM targets, `bench_real`, and `pyperformance`:

1. **Eliminating compiler-side overhead and GC pressure:** direct MIR -> `qbe.types.Fn` construction (`build_qbe_fn`),
   non-GC C++ `RawWords`/`ProfileStore`, `no_gc` unboxed `PyMemberDef` structs, a 512 MiB `mmap` VA arena cage, and
   pure-Python unboxed `array.array` integer collections.
2. **Eliminating deopt storms (`deopt_storms_1` & `deopt_storms_2`):** closing blind speculations, attributing
   spliced-callee exits back to callee profiles, rate-window/backoff storm control, and queue backpressure.
3. **General HIR/LLPy compiler layers (Layers 1-6):** O(1) `GuardVersionSet` subtype tables, set/dict-int fusion, SSA
   integer range analysis (`AnalyzeIntRanges`), inline packed QBE `Ref`, typed unboxed-int frameless calls (`[UB]`),
   loop/inline `array.array` free-threaded locking, frameless `list.clear()`, and caller splice-op budgets.
4. **CPython 3.15.3t upgrade & maintainability:** upgrading the pinned interpreter, capturing the repeatable checklist
   in `UPGRADING.md`, annotating every `paal/llpy/lib` helper with its CPython C counterpart, consolidating dataclass
   options for future AOT codegen, adding pure-Python `inline=True` value fields, and landing PEP 829 autoload, CI,
   JSDoc-checked `viz.mjs`, and the `astvm` real workload.

Over this span, settled self-accelerated 43-jitcase QBE+ASM execution on `amd64` dropped from `5.749 s` min
(`docs/106`) to **`2.865 s` min** (`2.828 s` ex-GC; **`2.785 s/rep`** settled in `profile_deep_l6.py qbe`, and
**`0.711 s/rep`** settled in `profile_deep_l6.py hir`), with bit-identical golden output (`21eeda64834480f4` on `amd64`,
`729a3467aa677c37` on `arm64`).

---

## 2. Direct MIR -> QBE Lowering & Non-GC C++ Probe Storage (`a4a8d1f`, `a86b571`, `0b4eb2e`, `90822cb`)

### 2.1 Zero-Record MIR -> QBE Construction & QBE Dataflow Groundwork (`a4a8d1f`)
- **Direct `build_qbe_fn` (`paal/mir/render.py`, `paal/mir/backend.py`):** Added `build_qbe_fn(fn, ctx)` plus
  `function_to_code` and `function_to_asm`, constructing `qbe.types.Fn` directly from MIR nodes on the normal
  in-process path without allocating intermediate `qbe.il.Record` objects or dispatching through `qbe.build.Builder`.
  `render_records` and `via_text=True` remain intact and byte-identical (`test_build_qbe_fn_matches_records_exactly`).
- **Word-array QBE liveness & wide stack coloring (`paal/qbe/{live,stack,rega}.py`):** Introduced dense/sparse
  word-array helpers (`_or_words`, `_update_in_words`, `_fill_live_sparse`), wide interference-row stack coloring
  (`_reuse_slots_wide`, `test_reuse_slots_wide_bitsets_with_mixed_widths_and_alignment`), and `_SavedMap` in `rega.py`.
- **Early Layer-1 HIR/LLPy primitives:** Added `BuildEmptySet` and zero-arg `list()`/`dict()`/`set()` lowering,
  `ll_dict_copy`, `try_neg_u64_mask`, leaf exact-type `isinstance` checks (`_is_leaf_exact_type`),
  `inline_refcounts_for` policy gating, `array.array` in `_LENGTHS`, and a guard preventing spliced `DictItem` inside a
  callee's own `try/except KeyError` from emitting a top-level deopting lookup.

### 2.2 `paal/_rt/words.{hh,cc}` (`RawWords` & `ProfileStore`) and Clean-Heap Hygiene (`a86b571`, `0b4eb2e`, `90822cb`)
- **`RawWords` & `ProfileStore` (`paal/_rt/words.{hh,cc}`):** Replaced Python-side probe-word buffers and dict-backed
  `ProfileStore` (`paal/hir/profiling/store.py`) with two non-GC C++ types:
  - `RawWords(nwords)`: `std::calloc`-backed fixed-address `uint64_t` array with zero GC tracking and zero-copy
    clean-thread adoption.
  - `ProfileStore`: thread-safe C++ probe-word store keeping Tier-1 probe buffers and cold `miss_store` buffers off
    Python's GC and `paal-scratch` mimalloc heaps (`paal/clean.py:take_scratch_deferred`, hardened in
    `paal/tests/test_clean.py`).
- **Clean-thread `_LFLAG` warmup (`90822cb`):** Added `paal/qbe/amd64/lea.py:ensure_lflag()` called from
  `_ensure_backend_loaded('amd64')` (`paal/mir/backend.py`), resolving the one-shot mutable global noted in Blocker 4
  of `docs/106`.

---

## 3. Runtime Structs (`no_gc`, Unboxed `PyMemberDef` Fields, Cached Hash) (`21dcf00`..`06b1755`, `089c2b9`)

### 3.1 HIR `LoadMember` & `StoreMember` (`21dcf00`)
- **`paal/_rt/plans.cc`:** Added `plan_member_attr(type, name)` and `plan_member_store(type, name, via_object_setattr)`
  returning `(version, offset, kind)` for primitive C `PyMemberDef` descriptors while fail-closing on `_Py_AFTER_ITEMS`
  and non-primitive descriptors.
- **HIR IR, passes, lowering & Vault:** Added `LoadMember` and `StoreMember` (`paal/hir/ir/ops.py`) for raw scalar
  reads/writes across `i8`, `u8`, `i16`, `u16`, `i32`, `u32`, `i64`, `u64`, `f32`, `f64`, and `bool` with zero
  refcounting and direct `Rep.INT`/`Rep.FLOAT`/`Rep.BOOL` results. Wired into `EliminateGuards`, `ForwardLoads`,
  `HoistInvariants`, `OptimizeRefcounts`, `frameless.py`, and Vault `MemberPlanCheck` validation (`test_attributes.py`,
  `vault/tests/test_modern.py`).

### 3.2 `paal/_rt/structs.{hh,cc}` (`eca307c`, `3cb1729`, `089c2b9`)
- **Minimal C struct-type factory (`_rt.make_struct_type`):** Keeps all annotation inspection and field ordering in
  Python; C++ validates bases, computes aligned C offsets, builds the heap type via `PyType_FromMetaclass`, attaches a
  compact `PaalStructMeta` descriptor (storing `n_obj`, `cached_hash_offset`, `flags` for `kMetaNoGc`/`kMetaPod`/
  `kMetaArena`, and `uint16_t obj_offsets[]`), and installs specialized deallocators:
  - `paal_struct_dealloc_pod`: pure scalar `no_gc` structs with no object slots or weakrefs
    (`_rt.is_pod_struct_type` in `3cb1729`, enabling POD refcount/finalizer elision in HIR).
  - `paal_struct_dealloc_nogc`: `no_gc` structs containing object references (decrefs `obj_offsets[]` without GC
    untrack).
  - `paal_struct_dealloc_gc`: GC-tracked structs carrying unboxed primitive `PyMemberDef` fields.
- **Atomic cached hash (`089c2b9`):** Added `paal_struct_cached_hash` for `@dc.class_extra_options(cache_hash=True)`
  structs. Stores `~h` in an unboxed `int64_t` slot via relaxed atomics so `0` cleanly represents "uncomputed" without
  colliding with valid hash `0` or CPython's `-1` error sentinel, invoking `__paal_compute_hash__` once on miss
  (`test_cached_hash_structs_and_inheritance`).

### 3.3 Compiler-Wide Adoption, Explicit Disposal & Dataclasses Package Split (`48cd404`, `2f9e055`, `2ce4459`, `435224f`, `06b1755`)
- Adopted `no_gc` + unboxed C members across hot compiler IR types: `paal/qbe/{types,il}.py` (`Ins`, `Tmp`, `Blk`,
  `Phi`, `Mem`, `Con`, `Num`, `Sym`, `Use`, `Addr`, etc.), `paal/hir/ir/{ops,graphs,states,values}.py`,
  `paal/mir/nodes.py`, `paal/cpy/ops.py`, `paal/asm/`, `paal/bytecode/decoding.py`, and `paal/opinfo/`.
- Added explicit `dispose()` teardown for cyclic `no_gc` IR graphs (`qbe.Fn.dispose()`, `hir.Graph.dispose()`) paired
  with `paal/hir/tests/test_lifetime.py` (`2ce4459`) and `paal/qbe/tests/test_lifetime.py` (`2f9e055`) asserting zero
  leaks under `gc.disable()`.
- Split monolithic `paal/utils/dataclasses.py` into `paal/utils/dataclasses/` (`processing.py`, `structs.py`,
  `extras.py`, `fields_.py`, `misc.py`, later adding `slots.py` in `d93c985` and `unboxed.py` in `49de1fa`).

---

## 4. Layer 1 Subtype/Set Optimizations & Deopt Storm Elimination (`933818a`, `3cb1729`, `99267cb`, `d7e999f`)

### 4.1 Layer 1: Megamorphic Subtypes, Set/Dict-Int Acceleration & Frameless Widening (`3cb1729`)
- **O(1) base-class subtype guard (`GuardVersionSet`, `paal/hir/lifting/subtypes.py`):** Compiles megamorphic
  slot/member/method accesses over shared IR hierarchies (`Op`, `Value`, `MirInst`, AST nodes) to a collision-free
  `uint32_t` `tp_version_tag` table lookup (`table[ver & mask]`) backed by `SiteWords`, with Vault relocation via
  `SubtypeTableSlot` / `SubtypeTableSpec` (`test_wave5_guard_version_set_*`).
- **Set and `dict`/`set` int-key specialization:** Added `ContainsSetInt`, `ContainsDictInt`, `SetIorSub` (fused
  zero-alloc `a |= b - c`), `SetAndLen` (fused zero-alloc `len(a & b)`), `VirtualSetIter` (with cold materialization
  via `paal_make_set_iter_steal`), unboxed s59 `SetAdd`/`SetDiscard`, inline probe-0 set helpers (`set_probe0_*_inline`,
  `ll_set_add_int`, `ll_set_discard_int`), and `paal_isinstance_pair_cache`.
- **Refcount, tuple, and frameless wins:** Added `LoadTupleItem(borrowed=True)` and `_borrow_tuple_items`,
  `_is_pod_struct` in `OptimizeRefcounts`, dead-end cold-bail blocks in `frameless.py` (`_cold_bail_blocks`,
  `frameless_active_plan`), and call-safe hoisting for local non-escaping arrays (`_is_local_nonescaping_array`).

### 4.2 Deopt Storm Elimination (`deopt_storms_1` in `933818a`, `deopt_storms_2` in `99267cb`)
Self-compilation and large OOP workloads exposed multi-thousand-deopt storms driven by blind speculations, unattributed
spliced-callee misses, and stale code staying live while recompiles queued. Two focused commits closed these:

- **`deopt_storms_1` (`933818a`):**
  - **Active recompile detach/restore (`paal/_rt/codestate.{hh,cc}`, `eval.cc`):** Added
    `paal_cs_detach_for_recompile_locked` / `paal_cs_restore_detached_locked` saving `(saved_entry, saved_direct,
    saved_frameless)` while a storm recompile is queued/in-flight so hot callers stop hammering the deopting code while
    counting `detached_calls`.
  - **Unified delta-based storm detection (`paal_rt_note_deopt`, `paal_rt_is_deopt_storm`):** Measures per-compile
    `delta` deopts and triggers early recompiles at `delta` = `24`, `32`, `48`, and multiples of `PAAL_DEOPT_STORM`
    (`64`).
  - **Dependency invalidation bound (`dep_valid_addr`, `engine.py`):** Tracks `dep_invalidations` per code object and
    caps `use_deps = inv <= 2` so rapidly mutated globals/types stop oscillating through watcher invalidation loops.
- **`deopt_storms_2` (`99267cb`):**
  - **Eliminated blind speculations:** Added `EmptyDicts` probe (`paal/hir/profiling/kinds/empty_dicts.py` watching
    `DICT_MERGE 1` so `GuardEmptyDict` is emitted only when an empty dict was observed) and gated `_pure_c_info` on
    observed argument types (`_observed_call_args`, preventing blind `list`/`tuple` guards on `''.join(genexpr)`).
  - **Spliced-callee exit attribution & `splice_rev`:** Extended `paal_hir_note_resume` (`paal/_rt/hir_frames.cc`) with
    `(callee_state, callee_offset)` so exits inside spliced bodies also notify the callee's code state; wired read-only
    `callee_stores` into `Lowerer._miss_targets` so cold misses inside spliced bodies directly record into the callee's
    profile; tracked monotonic `splice_rev` / `callee_splice_rev` so callers re-splice once a callee upgrades its PIC.
  - **`Callees` `miss_store` closure (`words.cc`, `engine.py`):** Extended `paal_profile_store_merge_miss` to `pid == 2`
    (`callees`: 7-word mono/func/arg0_cls/poly merge), added `paal_profile_callee_ex`, and added `_REPROF_BITS`
    selective re-profiling.
  - **Tiering, queue backpressure, rate window & ABC fix:** Raised `FIRST.promote_after = 16` (`tiers.py`) and
    `_COLD_BRANCH_MIN = 16` (`lifter.py`); added compile-queue `effective_threshold` backpressure above
    `PAAL_BACKPRESSURE_QUEUE_SOFT = 64` (`codestate.cc`, `eval.cc`); added a 5-second storm rate window
    (`PAAL_DEOPT_WINDOW_DEFAULT_NS = 5s`, `PAAL_DEOPT_COOLDOWN_NS = 30s`, `storm_window_ns` install arg) with
    exponential backoff (`backoff_shift` up to `<< 3` after 8 storm recompiles) so rare slow deopts never churn; and
    disallowed `IsSubclass` and `abc_cached` `IsInstance` in `frameless.py` (fixing infinite cold-ABC deopt loops after
    Vault reload).

### 4.3 Follow-Up Soundness & `SparseBitIntSet` Extensions (`d7e999f`)
- Fixed cross-thread `LoadField` zero-deopt ownership via `sr_try_new_compare` (`paal/cpy/builder.py`,
  `test_cross_thread_load_field_newref_with_lock_zero_deopt`).
- Added impure-tuple operand and `callee` arg0 profiling (`is_pure_key_const_tuple`, `ll_is_pure_key_tuple*`,
  `test_impure_tuple_operand_and_callee_arg0_profiling`) and zero-deopt fixes for `IntEnum` in `ContainsSetInt` /
  `TupleCompare` (`test_315_regressions.py`).
- Extended `SparseBitIntSet` with bulk and hybrid `BitIntSet` operations (`union_update_changed`, `ior_sub_changed`,
  `issubset_bitset`, `isdisjoint_bitset`, `inter_count_bitset`, `copy_inter_bitset`).

---

## 5. Layer 2: Pure-Python Int Collections, SSA Range Analysis & Cage Arenas (`ac4ce25`, `e8f2080`)

Detailed execution logs and verification measurements for Layer 2 live in
[`x/layer2_plan_and_log.md`](../../x/layer2_plan_and_log.md).

### 5.1 Pillar 1: `array.array` Ops, `AnalyzeIntRanges`, and `paal/utils/collections/`
- **HIR `array.array` acceleration:** Added `'I'` (`u32`) and `'B'` (`u8`) to `ArrayBuf`/`ArrayIntItem`/`StoreArrayInt`,
  unboxed `ArrayAppendInt` / `ArrayPopInt`, `VirtualSeqIter(array.array, unboxed_int=True)` (`ll_array_viter_next_int`),
  `array.array` support in `paal_fast_len`, and `PAAL_SEEN_ARRAY_INT`/`PAAL_SEEN_ARRAY_DBL` operand typecode profiling.
- **SSA integer range analysis (`paal/hir/passes/ranges.py`, `AnalyzeIntRanges`):** Dominator-tree preorder pass
  (iterative stack walk, avoiding a recursive closure reference cycle caught during lifetime testing) propagating sound
  closed intervals `[lo, hi] <= [-2**59, 2**59 - 1]` from constants, `Length`, `ArrayLen`, `LoadMember`, `RangeIdx`,
  `IntBitCount`/`IntBitLength`, `Ord`/`StrOrdItem`/`Bytes*`, loop-header `Phi` invariants (`(idx + 1) & mask`,
  `w &= w - 1` / `w >>= k`, monotone `i += k`), and dominated `IntCompare` branches. Eliminates `_check_s59`
  (`IntBinary.checked = False`), `IntAbs.checked = False`, `StoreMember.checked = False`, and `StoreArrayInt`/
  `ArrayAppendInt` element-range checks (`val_fits`), and folds provable comparisons to `ConstBool`.
- **`paal/utils/collections/`:** Implemented six pure-Python `array.array`-backed collections with **zero
  `__paal_struct__` annotations** and zero builtin-container fallbacks:
  `BitIntSet`, `SparseBitIntSet` (`bitset.py`), `HashIntSet` (`hashset.py`), `IntIntMap`, `IntMap` (`intmap.py`), and
  `IntList` (`intlist.py`). Verified with zero-mock JIT inspection tests (`test_collections_jit.py`, using
  `CompileReport` and `HirEngine.on_compile`) proving unboxed loops and hoisted `ArrayBuf`s with 0 steady-state deopts.
  In microbenchmarks (`x/layer2_plan_and_log.md`), `BitIntSet` ran **2.31x faster** than builtin `set` on bulk bitset
  algebra (`141.1 us` vs `326.4 us`).

### 5.2 Pillar 2: Zero-Naughty-Write `mmap` VA Arena Cage (`paal/_rt/arena.{hh,cc}`, `paal/utils/arena.py`)
- **VA cage layout & safety:** Reserves a process-wide **512 MiB** (`8192 x 64 KiB`, `PROT_NONE`, 0 RSS idle)
  64 KiB-aligned virtual address cage. Leaves CPython's `PyObject` header 100% untouched (`ob_flags`, `ob_gc_bits`
  unmodified). Deallocation performs a 2-instruction range test `(uintptr_t(p) - g_paal_arena_cage_base) <
  g_paal_arena_cage_size` and finds the chunk-aligned 64-byte `PaalArenaSlab` header (`PAALARN1`) at
  `uintptr_t(p) & ~0xFFFFULL`.
- **Biased slab refcounting & QSBR reclamation:** Each slab maintains a non-atomic `local_live` count on `owner_tid`
  while open and merges into atomic `shared_live` when sealed. Retired slabs wait out CPython 3.15t's QSBR grace period
  (batched 1x `qsbr_advance_goal()` per `arena_close_impl()`), recycle into a per-thread warm list capped at
  `kPerThreadReadyCap = 512` (32 MiB/thread, ~95-96% slab reuse during compile bursts), and return pages to the OS via
  `madvise` when idle (`_rt.arena_reclaim()` called automatically by idle `paal-jit` workers, `slabs_in_use == 0` at
  rest).
- **Explicit typed API, HIR bump lowering & Vault:** `arena.alloc(cls, *args, **kwargs)` (`ParamSpec`-typed,
  `METH_FASTCALL | METH_KEYWORDS`) for opt-in `arena=True` `no_gc` structs. HIR lowers `AllocInstance ... arena` to a
  compact 2-block call to shared `@mir_fn ll_arena_alloc_fast` (up to 4096 B, zero inline I-cache bloat) followed by
  spliced `cls.__init__`, paired with an inline cage POD fast dealloc path in `ll_close_sr_if_nofin` and fail-closed
  Vault `TypeCheck.require_arena_basicsize` validation (`test_arena_alloc_cached_cross_process`). Microbenchmarks
  (`x/layer2_plan_and_log.md`): `Tmp` **4.45x faster** (`91.0 ns` vs `405.1 ns`), `ObjNode` **2.03x faster** (`21.5 ns`
  vs `43.7 ns`), `Ins` **1.36x**, `Use` **1.32x**.
- **Compiler adoption:** Opted in all concrete `no_gc` IR classes across QBE (19 classes), MIR (31), CPY (20), and HIR
  (200 classes, 931 allocation sites), with `dispose(close_arena=False)` in `__del__` so cross-thread GC finalization
  lets C++ `Arena.__dealloc__` seal slabs cleanly without unraisable exceptions (`e8f2080` hardened fork/clean cases).

### 5.3 Layer 2 Recorded Verification (`x/layer2_plan_and_log.md`, CPython 3.15.2t PGO+LTO)
- **Self-accel:** QBE+ASM `amd64` `5.170 s` min (`5.007 s` ex-GC, 96.2% slab reuse), `arm64` `6.451 s` min (`6.110 s`
  ex-GC); HIR -> QBE -> ASM (40 targets) `1.268 s` min (`1.185 s` ex-GC, 95.3% slab reuse).
- **`hirbench real` (18 workloads):** **`0.4839x`** geomean (`-5.44%` vs `0.5118x` baseline; 0 errors, 0
  `still_compiling`).
- **`pyperformance` (`--columns "hir direct"`):** `0.6567x` geomean across 117 in-process benchmarks (`0.6991x` across
  all 121), with large multi-function apps improving (`sqlalchemy_declarative` `0.56x`, `sqlglot_v2_optimize` `0.58x`,
  `sphinx` `0.72x` vs Layer 1).
- **Correctness:** `4,265 passed, 0 failed` (`pytest -q -n 6`), `31/31` CPython stdlib soak modules (`0` unexpected
  diffs), `116/116` zero-unraisable-warning tests, `make check` 0 issues across 712 files.

---

## 6. CPython 3.15.3t Upgrade, `UPGRADING.md`, LLPy Annotations & `_rt` Cleanup (`7aee025`..`5f8b857`, `3b242e9`)

- **CPython `3.15.2t -> 3.15.3t` pin bump (`7aee025`):** Bumped `ref/cpython`, `paal/_rt/python.hh`,
  `paal/__about__.py`, `pyproject.toml`, `paal/pyops/__init__.py`, `Makefile`, `docker/wheel/Dockerfile`, `x/a64/*`,
  `DEVELOPING.md`, `README.md`, and `paal/tests/test_pin.py`. Audited and reconciled all 3.15.3 internal changes noted
  in `UPGRADING.md` (expansion of `_PY_EVAL_EVENTS_BITS` from 8 to 9 bits, `PyFunctionObject` field updates switched
  from STW to atomic acquire/release + delayed decref, `builtin_sum` tightened to `*CheckExact`, `f->f_funcobj`
  visiting in free-threaded GC stack walks, and non-immortalized NaN floats/complexes in `co_consts`).
- **`UPGRADING.md` (`7aee025`, `3b242e9`):** Added a 342-line repeatable version-upgrade checklist covering upstream
  diff triage, out-of-tree PGO+LTO and TSan builds (including container ASLR retry wrappers for `conftest`/
  `_freeze_module`), `build/` wiping trap on same-ABI patch bumps, pin grepping, and full verification.
- **`# cpy:` source annotations across `paal/llpy/lib/` (`7aee025`):** Annotated functions across `builtins.py`,
  `calls.py`, `containers.py`, `ints.py`, `mappings.py`, `runtime.py`, `seqs.py`, and `typechecks.py` with
  `# cpy: <cpython_file>:<symbol>` comments pointing to their CPython C counterparts, enforced automatically by
  `paal/llpy/tests/test_llpy.py` (`test_llpy_lib_cpy_annotations`).
- **C++20 style & readability cleanup across `paal/_rt/` (`5fb2991`..`5f8b857`):** Normalized formatting, multiline
  conditions, and brace discipline across all `paal/_rt/*.{hh,cc}` modules.

---

## 7. Self-Acceleration Layers 3-6 (`089c2b9`..`d117730`)

### 7.1 Layer 3: Inline Packed `Ref`, QBE `BSet` Migration & Pure Type Calls (`089c2b9`)
- **Inline packed `Ref` (`paal/qbe/types.py` and across `paal/qbe/`):** Replaced the heap/arena-allocated `Ref` struct
  with a plain packed 32-bit `int` (`Ref: ta.TypeAlias = int`, layout `(ty << 29) | (val & 0x1FFFFFFF)` with `RTMP == 0`
  so `R == 0`, `TMP(t) == t`, and `0 < r < TMP0` tests physical registers directly). Kept readable `make_ref`,
  `ref_type`, `ref_val`, `TMP`, `CON`, `SLOT`, `CALL`, `MEM`, `INT` helpers and verified via
  `test_ref_sugar_helpers_optimize_away_in_hir` (`paal/qbe/tests/test_units.py`) that HIR eliminates all call overhead.
  Split `Ins.arg` into scalar `Ins.arg0`/`Ins.arg1` fields to remove per-instruction 2-tuple allocations.
- **Broad QBE `BSet` migration:** Migrated QBE's hot liveness, spilling, register allocation, SSA use, and stack passes
  (`live.py` `_SparseLive`/`_DenseLive`, `stack.py` `_WideState`, `rega.py`, `spill.py`, `ssa.py`) onto
  `BitIntSet`/`SparseBitIntSet` and flat `array.array` buffers.
- **Pure `CallC` constructors & CPY frame-state pass:** Added `paal_type_call1/2/3` (`paal/llpy/lib/seqs.py`) for
  pure `CallC` invocations of `array.array` and `range` (`test_pure_type_callc_array_and_range_cached_cross_process`),
  `_try_drop_pure_leaf_resumed`, `_code_returns_int`, and CFG-aware `_fs_step`/`_fs_meet` frame-state propagation in
  `paal/cpy/passes.py`.
- **Archived live self-accel prototype (`ac61563`):** Committed `x/self_accel.patch` capturing an experimental live
  worker self-acceleration prototype (`self_threshold`, `self_prefixes`, `self_interleave`, `self_max_bytecode`,
  `set_thread_self_accel`) matching `docs/106`'s checklist. Live self-acceleration remains **off by default** in
  `paal.install()`.

### 7.2 Layer 4: Typed Unboxed-Int Frameless ABI (`[UB]`) & Loop Array Lock Elision (`765ca92`, `3384d4b`, `ed796ea`, `38d4204`)
- **Typed unboxed-int frameless calling convention (`[UB]` entries):**
  - Defined a compact 14-bit signature (`pack_unboxed_sig(arg_int_mask, ret_kind, nparams)` in `paal/hir/ir/ops.py`:
    bits `0..6` = raw s59 `int64_t` arg mask for up to 7 params, bits `8..9` = return kind `UNBOXED_RET_OBJ` or
    `UNBOXED_RET_INT`, bits `10..13` = `nparams`).
  - Added `_rt.set_unboxed_entry`, `_rt.state_unboxed_sig`, and atomic `fast_unboxed_target` publication in
    `paal/_rt/codestate.cc` + `compute_unboxed_sig` / `unboxed_waiting_states` in `paal/hir/lowering/frameless.py`,
    caller direct-unboxed dispatch in `paal/hir/lowering/calls.py`, Vault relocation support, and bottom-up caller
    re-tier wakeups when callees publish `[UB]` entries (`38d4204`).
- **Loop-level `array.array` lock elision (`ArrayBuf.lock_slot`, `ArrayUnlock`):** Added `_attach_array_locks`
  (`paal/hir/passes/hoisting.py`) and `ll_unlock_array_slots` (`paal/llpy/lib/seqs.py`) so non-clobbering loops over
  `array.array` run lock-free on single-threaded runs and acquire `ob_mutex` once in the preheader (releasing on all
  exits/leaves/exceptions) under multi-threaded execution (`test_tsan_concurrent_array_locks_and_inline_ops`).
- **Additional Layer 4 wins:** `_rt.arena_clear_list` + `paal_struct_clear_nogc_slots` for fast bulk clearing of
  arena-backed lists; QBE `asmemit` template caching (`_warm_template`/`_get_template`) and two-pass flat `use` scatter
  in `paal/qbe/ssa.py`; `_elide_dead_materialize_locals` (`3384d4b`); and `_sink_single_frame` in `paal/cpy/passes.py`.

### 7.3 Layer 5: Inline MT Array Ops, Unboxed Locals Across Frameless Calls & Compact Helpers (`567915f`)
- **Free-threaded inline single-op `array.array` access (`paal/hir/lowering/builtins.py`):** Added
  `_emit_array_acquire_inline` / `_emit_array_release_inline` (ST/unique fast path, enclosing `lock_slot` alias check,
  non-blocking `casb(ob_mutex, 0 -> 1)` MT path) and single-typecode matching (`_emit_array_tc_match`,
  `operand_array_tc`), removing remaining MT deopts on standalone `array.array` reads/writes (`test_layer5_*`).
- **Preserving unboxed locals across frameless calls (`lifter.py`, `calls.py`, `test_pending.py`):** Added
  `call_out(..., keep_locals=True)` and `ran_python(..., defer_frame_guard=True)` paired with lazy
  `_check_pending_frame_obj`, avoiding redundant spill/reload of unboxed locals around frameless calls while still
  honoring `sys._getframe(1).f_locals` mutations (`test_keep_locals_across_frameless_calls_and_flocals_mutation`).
- **Code-size and compile-speed hygiene:** Factored compact out-of-line helpers `ll_box_int_nonsmall`, `ll_box_float`,
  and `ll_read_global_cell`; scoped `llpy`'s inline AST cache per compile (`push_inline_ast_cache` /
  `pop_inline_ast_cache`); added `SparseBitIntSet` in-place merge; and reduced allocations in `paal/mir/render.py` and
  `paal/qbe/rega.py`.

### 7.4 Layer 6: Frameless `list.clear()`, Splice Budgets & `[UB]` Wait Tuning (`d117730`)
- **Frameless-safe `list.clear()` (`paal/llpy/lib/seqs.py`):** Added `ll_list_clear_nofin` checking built-in
  finalizer-free element types and POD structs (`STRUCT_DEALLOC_POD_ADDR` with `tp_finalize == NULL`) under
  unique-owner or `mutex_trylock`, bailing untouched to `PyList_Clear`/deopt on any object that might run `__del__`
  (`test_frameless_list_clear_and_finalizer_bailout`, `test_ll_list_clear_nofin_edge_cases`, and TSan stress
  `test_tsan_concurrent_frameless_list_clear_and_sparse_bitset`).
- **Caller splice budgets & large non-loop refcount policy (`inlining.py`, `compiling.py`):** Added cumulative
  caller-level splice-op caps (`_MAX_TOTAL_SPLICED_OPS_STRAIGHT = 400`, `_MAX_TOTAL_SPLICED_OPS_LOOP = 1600`, exempting
  tiny helpers `<= 18` instrs / `<= 20` ops) and updated `inline_refcounts_for` to disable inline refcounts on large
  (`> 300`-block) straight-line functions (`test_inline_refcounts_large_nonloop_and_splice_budget`).
- **Widened `[UB]` caller wakeup (`compiling.py`, `engine.py`):** Extended `unboxed_waiting_states` eligibility to
  `4 * FRAMELESS_MAX_MACHINE_BYTES` with `ub_wait_all` single-retier gating so large hot callers still wait cleanly for
  all unboxed callees before re-tiering once. Added `SparseBitIntSet.to_array_into` and extracted
  `_Rega._pmrec_break_cycle`.

---

## 8. Dataclass Options Consolidation & Pure-Python Field Inlining (`02a3a3b`, `9960c68`, `7aaaf68`, `49de1fa`)

### 8.1 Four Unified Dataclass Option Decorators (`9960c68`, `49de1fa`)
Replaced the ad-hoc `@dc.no_gc`, `@dc.arena`, `@dc.unboxed`, and `dc.unboxed_as` decorators across the entire codebase
(66 files in `9960c68`) with four structured decorators designed cleanly for future AOT / build-time dataclass codegen:

- **Layout / allocation options (`paal/utils/dataclasses/{structs,unboxed}.py`), stored as plain dicts under
  `__paal_struct__` (on class dict and field metadata so external/AOT consumers need not import private option types):**
  - `@dc.class_struct_options(no_gc=..., arena=..., unboxed=...)`
  - `dc.field_struct_options(unboxed=...)`
- **Internal `paal` options (`paal/utils/dataclasses/extras.py`), stored as frozen option dataclasses under
  `__paal_dataclass_extra__`:**
  - `@dc.class_extra_options(cache_hash=..., repr_id=..., terse_repr=..., default_repr_fn=...)`
  - `dc.field_extra_options(repr_fn=..., repr_priority=..., inline=...)`

(`49de1fa` subsequently factored `UnboxedType`, `UNBOXED_TYPES`, `_UNBOXED_MEMBER_ALIGNS`, and `_infer_auto_unboxed`
into `paal/utils/dataclasses/unboxed.py`.)

### 8.2 Pure-Python `@dc.field_extra_options(inline=True)` & HIR Escape Support (`9960c68`, `7aaaf68`)
- **Pure-Python flattening (`paal/utils/dataclasses/inline.py`, `processing.py`):**
  - An `inline=True` field targeting a frozen slotted dataclass `T` (recursively) replaces its own reference slot with
    flat backing slots `__dataclass_inline_<path>__` on the outer class (inheriting unboxed C member widths where
    applicable) and exposes the logical field through generated `@property` getter/setter and `__getstate__`/
    `__setstate__` methods.
  - `7aaaf68` extended `inline=True` to nullable **`T | None`** fields using a disjoint `'bool'` presence slot
    `__dataclass_inline_present_<path>__` and `utils.reflect` optional-alias resolution, zeroing/clearing leaf slots on
    `None`.
  - Semantics are 100% identical between `ceval` and HIR.
- **HIR `EscapeAnalysis` pairing (`paal/hir/passes/escape.py`):**
  - `9960c68` added `_virtualize_alloc_instances` for multi-block `AllocInstance` scalar replacement across property
    getter/setter boundaries.
  - `7aaaf68` added `_thread_nullable_alloc_joins` to jump-thread nullable `AllocInstance | Const(None)` joins so
    `if x.sym is not None: ...` eliminates temporary allocations on both arms.
  - Verified with cross-process Vault reload and layout-invalidation tests
    (`test_inline_field_virtual_record_cross_process_vault_reload_and_invalidation`,
    `test_nullable_inline_fields_and_frozen_callrecord_cached_cross_process`).
- **QBE adoption:** Applied `inline=True` to QBE `Sym` fields (`Con.sym`, `Mem.offset`, `Tmp.alias_sym`,
  `test_symbol_values_are_inlined_without_sharing_mutable_payloads`) and `il.Def` fields (`paal/qbe/il.py`,
  `test_il_def_fields_are_inlined`).

---

## 9. Runtime Infrastructure, CI, `viz.mjs`, and `astvm` Workload (`628564e`, `f2e0b51`, `6245295`, `d21f3cc`..`f0c72a4`, `6831277`)

- **Fork hooks, `Config`, and PEP 829 `paal-autoload` (`628564e`, `f2e0b51`):**
  - Added `paal/utils/forkhooks.py` (priority-ordered fork hook manager).
  - Added `paal/config.py` (`Config` dataclass + `PAAL_CONFIG` JSON env var for the PEP 829 `.start` entrypoint) and
    implemented `paal/autoload.py:do_autoload()` (skipping `paal`, `paal.__main__`, `paal.cli`, and `paal.mir.worker`,
    installing before user code, and registering `atexit` shutdown; tested in `paal/tests/test_autoload.py`).
- **GitHub Actions CI & JUnit reporter (`d21f3cc`..`f0c72a4`):** Added `.github/workflows/ci.yml`,
  `docker/ci/Dockerfile`, `Makefile` `ci` target, and `paal/tools/gha/junit.py` (477-line JUnit XML parser emitting
  GitHub Actions annotations and failure exit codes).
- **Type-checked `paal/viz/viz.mjs` (`b21ad91`) & `tour.html` (`6245295`):** Migrated `paal/viz/viz.js` (616 lines) to
  JSDoc-annotated `paal/viz/viz.mjs` (`// @ts-check`, 1,063 lines, aligned with `CODESTYLE.md`), updated `MANIFEST.in`,
  `pyproject.toml`, `README.md`, and `paal/viz/html.py`; checked in sample `tour.html`.
- **19th `bench_real` workload (`6831277`):** Added `paal/tools/bench_real/workloads/astvm.py` (`omxtra.astvm`),
  exercising a closed-object-space guest AST VM with classes, generators, capabilities, and checkpoint replay, wired
  into `paal/tools/bench_real/registry.py` and `paal/tests/test_bench_real.py`.

---

## 10. Archived Benchmark Trajectory (In-Repo Sources Only)

All numbers below come directly from archived in-repo logs (`docs/106`, `x/layer2_plan_and_log.md`, and `docs/109`).
Per-layer intermediate timings for Layers 3, 4, and 5 were not archived in git and are intentionally omitted here.

| Milestone | Source / Interpreter | QBE+ASM `amd64` min (43 jitcases, 189,867 IL lines) | QBE+ASM `arm64` min | Full HIR -> ASM | Notes |
|---|---|---:|---:|---:|---|
| Pre-Layer-1 (`docs/106`) | `docs/106` (3.15.2t PGO+LTO) | `5.749 s` (`6.239 s` avg) | - | - | `21eeda64834480f4`, 506 deopts |
| Post-Layer-1 + `deopt_storms_2` | `x/layer2_plan_and_log.md` (3.15.2t PGO+LTO) | `4.973-5.085 s` (`4.851 s` ex-GC) | - | `1.228-1.313 s` (40 targets) | `hirbench real` `0.462x` (18 workloads) |
| Post-Layer-2 (`ac4ce25`) | `x/layer2_plan_and_log.md` (3.15.2t PGO+LTO) | `5.170 s` (`5.007 s` ex-GC) | `6.451 s` (`6.110 s` ex-GC) | `1.268 s` (`1.185 s` ex-GC) | 95-96% slab reuse; `pyperf` `0.6567x` (117 in-proc) |
| Post-Layer-6 + `inline=True` (`b21ad91`) | `docs/109` (3.15.3t PGO+LTO) | **`2.865 s`** (`2.828 s` ex-GC) | **`3.345 s`** (`3.279 s` ex-GC) | **`0.711 s/rep`** (`profile_deep_l6 hir`) | `2.785 s/rep` (`profile_deep_l6 qbe`), `.text` 16.1 MB, exact SHA parity |

---

## 11. Chronological Reference Commits (`c9405df..6831277`)

| Milestone / Topic | Commits | UTC Date |
|---|---|---|
| `106-live-self-acceleration-readiness-and-blockers.md` | `c9405df` | 2026-12-05 |
| Direct MIR -> QBE (`build_qbe_fn`), word-array liveness, early Layer 1 | `a4a8d1f` | 2026-12-06 |
| `paal/_rt/words.{hh,cc}` (`RawWords`, `ProfileStore`), clean adoption, `_LFLAG` warmup | `a86b571`, `0b4eb2e`, `172ce94`, `90822cb`, `c9c2a43` | 2026-12-07 |
| HIR `LoadMember`/`StoreMember` + `paal/_rt/structs.{hh,cc}` + `no_gc` compiler adoption | `21dcf00`, `48cd404`, `eca307c`, `2f9e055`, `2ce4459`, `435224f` | 2026-12-08..09 |
| `paal/utils/dataclasses/` package split | `06b1755`, `d93c985` | 2026-12-09..10 |
| `deopt_storms_1`, Layer 1 (`GuardVersionSet`, sets, POD, frameless), `deopt_storms_2` | `933818a`, `3cb1729`, `99267cb` | 2026-12-09 |
| `paal/utils/forkhooks.py`, `paal/config.py`, PEP 829 `paal/autoload.py` | `628564e`, `f2e0b51` | 2026-12-09 |
| Layer 2: `paal/_rt/arena.{hh,cc}`, `AnalyzeIntRanges`, `paal/utils/collections/` | `ac4ce25`, `e8f2080` | 2026-12-10 |
| ThreadSanitizer support (see `107-tsan-support.md`) | `7fffe9b`, `18cfeaf`, `a5a549d` | 2026-12-10 |
| CPython 3.15.3t upgrade, `UPGRADING.md`, `# cpy:` `llpy` annotations, `_rt` style pass | `7aee025`..`5f8b857`, `3b242e9` | 2026-12-10 |
| `tour.html`, cross-thread `LoadField` & impure-tuple profiling fixes, `SparseBitIntSet` ops | `6245295`, `d7e999f` | 2026-12-10 |
| Layer 3: inline packed `Ref`, `Ins.arg0`/`arg1`, QBE `BSet`, `cache_hash`, `paal_type_call*` | `089c2b9` | 2026-12-11 |
| Archived experimental `x/self_accel.patch` | `ac61563` | 2026-12-11 |
| Layer 4: `[UB]` unboxed-int frameless ABI, loop array lock elision, `arena_clear_list` | `765ca92`, `3384d4b`, `ed796ea`, `38d4204` | 2026-12-11..12 |
| Layer 5: inline MT array ops, `keep_locals` across frameless calls, compact helpers | `567915f` | 2026-12-12 |
| Layer 6: frameless `list.clear()`, caller splice budgets, `ub_wait_all` | `d117730` | 2026-12-13 |
| Unified 4 dataclass option decorators & pure-Python `inline=True` (`T` and `T \| None`) | `02a3a3b`, `9960c68`, `7aaaf68`, `49de1fa` | 2026-12-13..14 |
| GitHub Actions CI (`ci.yml`, `docker/ci`, `gha/junit.py`) & JSDoc-checked `viz.mjs` | `d21f3cc`, `b21ad91`, `1e5cae9`..`f0c72a4` | 2026-12-14..15 |
| `paal/asm` performance (see `108-paal-asm-performance.md`) | `98263ca` | 2026-12-15 |
| `astvm` real benchmark workload (`omxtra.astvm`) | `6831277` | 2026-12-15 |
| Pure-Python `dc.Soa[T]` & post-mortem (see `109-pure-python-soa-and-postmortem.md`) | `8446189` | 2026-12-15 |
