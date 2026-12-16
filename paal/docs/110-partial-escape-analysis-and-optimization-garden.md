# 110 - Unified CFG-Wide Partial Escape Analysis (`escape/`), Optimization Garden, and `struct` Ops

> **Status:** Complete, cut over, and verified (`make check` 748/748 files, 42/42 Optimization Garden `--hir-refs 8`, 132/132 core HIR `--hir-refs 8`, 70/70 `--hookless`, 46/46 Vault, 2,236 passed / 1 skipped / 1 xfailed on `--skip-backends paal`, 1,739 passed / 162 skipped on backends + independence/lazy, 24/24 CPython stdlib soak with 0 differing, 14/14 isolated TSan with 0 reports, `g++`/`clang++ -U__linux__ -Wall -Wextra -Werror` syntax checks clean).
>
> **Summary Outcome:** Replaced the 10,859-line monolithic `paal/hir/passes/escape.py` with a clean-room, structured CFG-wide Partial Escape Analysis (PEA) package at `paal/hir/passes/escape/`, established a 42-test zero-mock declarative **Optimization Garden** (`paal/hir/tests/garden/`), merged `x/structs.patch`, and caught & fixed a genuine mid-function CPython TLBC data race in `paal/_rt/hir_frames.cc`. Uncontended A/B benchmarks beat legacy `escape.py` across the board: QBE self-accel `amd64` `2.737 s` vs `2.753 s` (`2.8x` less GC, `-41%` deopts), `hirbench real` geomean `0.464x` vs `0.478x` (`-130 s` compile/warmup), and `pyperformance` geomean `~0.970x` led by `raytrace` at **`93.5 ms` vs `160.5 ms` (`1.72x` faster)**.

---

## 1. Motivation ("Code Red" on Legacy `escape.py`)

By the end of the `dc.Soa` work (`109-pure-python-soa-and-postmortem.md`), `paal/hir/passes/escape.py` had grown to **10,859 lines**, with `_try_virtualize_alloc_instance` alone spanning ~2,400 lines of stacked ad-hoc CFG regimes (`_dominated_multi_store_ok`, `lem_info`, `post_resumed_redirects`, `mixed_topo`, `cold_esc`, and separate siloed pipelines for `AllocInstance`, `CallRecord`, and `BuildTuple`). Every new real-world control-flow shape or cold-branch op required another special-case carveout — turning escape analysis into the exact whack-a-mole maintenance hazard HIR was built to leave behind.

This work chunk executed a full graduation of escape analysis onto a structured, extensible foundation in four disciplined stages:

1. **Step 0 — Merge `x/structs.patch`:** Bring direct native `struct` packing/unpacking into HIR and LLPy before locking down the optimization catalog.
2. **Phase 1 — Optimization Garden (`paal/hir/tests/garden/`):** Build a permanent, zero-mock, end-to-end suite guarding every major optimization PAAL HIR relies on (plus explicit target cases for CFG-wide partial escape analysis).
3. **Phases 2–4 — Parallel `escape2/` Implementation & Uncontended A/B Verification:** Build the new CFG-wide PEA pass side-by-side behind a temporary `PAAL_ESCAPE2` switch so any correctness, refcount, TSan, or benchmark delta could be isolated directly against legacy `escape.py` without touching git history.
4. **Phase 5 — Cutover (`escape2/` → `escape/`) & Final Seal:** Delete legacy `escape.py`, remove the temporary toggle, promote all 9 PEA garden targets to strict passing tests, and re-verify the entire repository matrix.

---

## 2. Native `struct` Ops (`x/structs.patch`)

Merged `x/structs.patch` cleanly against `8446189` and integrated it with PAAL's free-threaded buffer-caching machinery:

- **Stateless compile-time layout planner (`paal/hir/ir/structs.py`):** `StructField` and `StructPlan` parse constant standard (`=`, `<`, `>`, `!`) and native (`@`/unprefixed) scalar formats (`b`/`B`/`?`/`h`/`H`/`i`/`I`/`l`/`L`/`n`/`N`/`q`/`Q`/`f`/`d`, up to 8 fields / 64 bytes) into exact byte offsets, scalar kinds, endianness, and zero-fill pad offsets, cross-checked against `struct.calcsize` with zero global cache state (keeping `paal-scratch` leak-free).
- **HIR ops (`paal/hir/ir/ops.py`, `lifting/`, `lowering/`, `passes/`, `vault/reloc.py`):** Added `StructPack`, `StructPackInto`, `StructCheckOffset`, `StructUnpackBytes`, and `StructUnpackByteArray`, plus `LoadUnaligned`/`StoreUnaligned` MIR lowering support (`paal/mir/builder.py`) and Vault relocation/serialization coverage.
- **LLPy runtime helpers (`paal/llpy/lib/structs.py`, `paal/llpy/stubs.py`):** Direct free-threaded buffer locking, bounds validation, and pack/unpack helpers annotated with their corresponding CPython 3.15.3 `Modules/_struct.c` implementations (`Struct_pack_into_impl`, etc.).
- **Free-threaded `ArrayCache` safety (`paal/hir/passes/hoisting.py`):** Added `StructPackInto` and `StructUnpackByteArray` to `ArrayCache._is_clobber` so `ArrayCacheLoad` never holds an `ob_mutex` across `struct` buffer locks (preventing lock-order inversions in multi-threaded runs).
- **Tests (`paal/hir/tests/test_struct.py` & Garden):** Full interpreter-parity, refcount, exception, endianness, alignment, and Vault tests.

---

## 3. The Optimization Garden (`paal/hir/tests/garden/`)

To prevent silent regressions during this rewrite (and every future compiler pass), we built a **42-test Optimization Garden** under `paal/hir/tests/garden/`. Every test compiles real Python end-to-end through `HirEngine` with **zero mocks and zero monkeypatches**, asserting exact IR invariants (forbidden/required ops, per-block placement, `[FL]` frameless / `[UB]` unboxed entries) alongside interpreter parity and `--hir-refs 8` refcount checks via `paal/hir/tests/garden/helpers.py` (`assert_garden`, `block_sections`, `count_op`).

| Module | Tests | What It Guards |
|---|---:|---|
| `test_escape_garden.py` | 19 | **Section A (10):** Baseline escape/virtualization (`AllocInstance`, `CallRecord`, `BuildTuple`, nested records, inline & nullable-inline fields, `dc.Soa` views, dead box-local elision) plus soundness traps (`__del__` / weakref overwrite order). **Section B (9):** CFG-wide PEA targets (cold-branch sinking for `AllocInstance` / `CallRecord` / `BuildTuple`, cross-type nested virtualization, diamond mutable slotted structs, tagged nullable virtual merges, `CallRecord` across spliced calls, loop-carried mutable records, loop-carried `BuildTuple`). |
| `test_iters_garden.py` | 6 | Virtual iterators: `range`, `list`, `tuple`, `str`, `bytes`, `array.array`, slices, `enumerate`, `reversed`, `dict`, `set`, and `VirtualTupleIter`. |
| `test_hoisting_garden.py` | 4 | `ArrayBuf` lock-elision, `paal/utils/collections/` native unboxed compilation, clobber-aware `ArrayCacheLoad` / `ArrayCacheSuspend`, and loop-invariant hoisting. |
| `test_calls_garden.py` | 5 | Frameless `[FL]` & unboxed `[UB]` direct entries, call splicing, polymorphic PICs, pure `CallC` lowering, and `isinstance` / ABC caching. |
| `test_structs_and_fusions_garden.py` | 8 | `no_gc` / `PyMemberDef` unboxed structs, `arena.alloc` inline bump allocation, `struct` pack/unpack ops, `ForwardLoads`, container/sequence fusions, and multi-optimization combinations. |

All 9 Section B PEA tests began as `xfail` on legacy `escape.py` and graduated to strict passing assertions upon cutover (**42 passed, 0 xfailed, 0 xpassed**).

---

## 4. Unified CFG-Wide Partial Escape Analysis (`paal/hir/passes/escape/`)

### 4.1 Package Layout

Legacy `escape.py` (10,859 lines) is replaced by a structured package with clear boundaries between the core PEA engine, iterator virtualization, and peephole fusions:

```text
paal/hir/passes/escape/
  __init__.py          (4 L)   Exports EscapeAnalysis
  pass_.py            (98 L)   Pass driver: PEA -> dead-box & tuple fusions -> iters -> PEA -> container fusions
  common.py          (658 L)   Shared IR, type, ownership, and bytecode-liveness utilities
  iters.py         (2,399 L)   Iterator virtualization (VirtualRangeIter, VirtualSeqIter, dict/set/enum/reversed)
  fusions.py       (2,064 L)   Dead boxed-local elision, tuple compare/dict-lookup fusions, container fusions
  pea/
    __init__.py       (23 L)   run_partial_escape_analysis entry point
    model.py         (414 L)   Extensible ObjectDesc hierarchy & abstract state lattice
    effects.py       (188 L)   Pure declarative effect records (PeaPlan)
    analysis.py    (4,417 L)   Forward RPO abstract interpreter, loop speculation & abort fixpoint
    commit.py      (1,955 L)   Transactional 6-stage graph committer & SSA refcount closure
```

### 4.2 Extensible Object Model (`pea/model.py`)

Rather than duplicating CFG logic per allocation kind, PEA models every virtualizable object through a common `ObjectDesc` base class:

- **`AllocDesc`:** Heap instances created by `AllocInstance` (slotted classes, `no_gc` structs with `PyMemberDef` primitive fields, `SoaView`, and non-slot managed-dict instances).
- **`RecordDesc`:** Pure `CallRecord` dataclass instances (both frozen and mutable).
- **`TupleDesc`:** Fixed-length `BuildTuple` instances.
- **Future extension seam:** Mutable container descriptors (`BuildList`, `BuildEmptyDict`) plug directly into `ObjectDesc` using the same `FieldSlot` / `ObjState` / `VirtualState` / `PeaPlan` machinery without rewriting the CFG analysis or commit engine.

Each live virtual object `VId` carries a map `FieldKey -> FieldSlot` (`val`, nested `vid`, `owned`, `needs_dup`, `stolen_from_alloc`, `boxed_from`, `meta`) inside `ObjState` (`kind: 'virtual' | 'half_virtual' | 'escaped'`), while `VirtualState` tracks:
- `objects: dict[VId, ObjState]`
- `aliases: dict[Value, VId]` and `null_markers: set[Value]` (separating folded `SwapLocal`/`StoreField` NULL-slot outputs from live virtual aliases so stripping their `Release`/`Close` never triggers premature `release_dtors`!)
- `nullables: dict[Value, NullableVirtual]` (tagged `Virtual | Const(None)` merges backed by an explicit boolean tag `is_none`)
- `locals_: dict[int, LocalBinding]` and `slot_has_real: set[int]`
- `unboxed_loads: dict[Value, tuple[Value, VId]]` and `folded_vals: dict[Value, tuple[Value, VId]]` (every downstream value rewrite carries its owning `VId`).

### 4.3 Pure Effect Plan & Forward RPO Analysis (`pea/effects.py`, `pea/analysis.py`)

Analysis performs **zero in-place mutations on the IR graph**. Instead, it runs a single forward RPO abstract interpretation (with optimistic fixed-point loop speculation) and builds a pure `PeaPlan` of declarative effects (`MatRequest`, `SnapshotReq`, `FoldOp`, `SyntheticPhi`, `ResumedCut`, `LocalExitMat`):

1. **CFG-wide partial escape & cold-branch sinking:** At any CFG merge where an object is `virtual` on one arm and `escaped` on another, PEA synthesizes an edge materialization (`MatRequest(is_edge_mat=True, edge_target=blk)`) only on the escaping arm (or splits critical edges during commit), keeping the hot non-escaping path completely allocation-free.
2. **Compatible merges & tagged nullables:** Distinct virtual allocations of the same descriptor/field layout merging at a join point become a single derived virtual object with `SyntheticPhi`s per field; `Virtual | Const(None)` merges become a `NullableVirtual` tracked by an `is_none` boolean `SyntheticPhi`, eliminating allocation even across optional-return / conditional-init patterns.
3. **Optimistic loop-header speculation (`_analyze_loop`):** At natural loop headers (properly unioning all back-edges per header), live entry virtual objects are speculatively kept virtual with loop-header `SyntheticPhi`s per field/local/live-flag. If any back-edge escapes a speculated object or mismatches its field set, that `VId` is added to `lm.forced_escape_vids`, loop body blocks (including `_skipped_cold_blocks` and `_resumed_cuts`) are cleanly reset, and the loop re-runs to a sound fixed point without ever rolling back graph mutations.
4. **Cross-type nested virtualization:** A `BuildTuple` inside a slotted `AllocInstance`, a `RecordDesc` inside an `AllocDesc`, or multi-level nested dataclasses stay completely virtual as a single graph of `FieldSlot.vid` links. Materializing an outer object recursively materializes any still-virtual inner object (`MatRequest(is_nested_mat=True)`) on the escaping path only.
5. **Cold `Resumed` cuts & nested constructor unwinds:** Spliced-call / spliced-constructor cold `Resumed` arms joining a hot virtual object are cut to direct `Leave` exits (`ResumedCut`), and clean pre-init ops inside nested constructor splices iteratively unwind `SnapshotReq.rewind_state` to the outermost clean `alloc_op.state` (smallest `CalleeFrame` depth) so cold deopts re-enter cleanly before any partial allocation occurred.
6. **Universal `VId`-ownership abort-propagation fixpoint (`_finalize_plan`):** Before commit, `_finalize_plan` filters unprofitable candidates (escaped immediately in their defining block with zero benefit) and runs a transitive fixpoint over all active `VId`s:
   - Every coupled derived `VId`, placeholder (`SyntheticPhi`/`MatRequest`/`Dup` capture), fold, op-arg rewrite, Phi-incoming rewrite, terminator rewrite, `SnapshotReq` (`escaped_val_vids`, `strip_drop_vids`, effective `rewind_state`), borrowed local backing store (`_vid_borrowed_locals`), non-slot managed-dict snapshot requirement, and kept `ResumedCut` prefix op is verified against `del_val_owner`.
   - If any kept op, Phi, terminator, or uncovered `FrameState` still references a deleted value or dead placeholder, the owning `VId` is cleanly aborted and propagated to fixpoint — making dangling `v-1` placeholders and non-dominating uses structurally impossible.

### 4.4 Transactional 6-Stage Commit (`pea/commit.py`)

Given a verified `PeaPlan`, `commit.py` applies all transformations in six deterministic stages:

1. **Cold `Resumed` cuts:** Truncate cut `Resumed` blocks to `Leave` and prune/collapse join `Phi`s.
2. **Synthetic `Phi` materialization:** Convert `SyntheticPhi`s into real IR `Phi`s, splitting critical edges automatically and coercing incoming values (`Const*`, `Box*`, owned `Dup`) to match the `Phi`'s `Rep`.
3. **Field ownership captures:** Emit `Dup` captures for non-const, non-unmodified-param `Rep.REF` fields owned by active virtual objects.
4. **Block op rewrites & deferred materialization:** Delete eliminated allocation sites (preserving `GuardClassVersion`/`GuardFunction`/`GuardCell` for `RecordDesc`), emit `MatRequest` allocations (including `StoreMember` with exact `cls`/`via_object_setattr` metadata for Vault compatibility), apply all `FoldOp` rewrites, and patch cold `FrameState`s with lazily emitted `VirtualRecord`/`VirtualTuple` snapshots or `rewind_state`.
5. **Compositional linear SSA refcount closure:** Compute exact backward liveness over all owned virtual captures (including unconsumed `is_nested_mat` materializations) and emit balanced `Close`/`Release` ops at virtual death and `state.drops` (promoting borrowed stack entries to `dup=True` as needed) on in-range leaving ops/terminators.
6. **Dead boxing cleanup:** Remove `BoxInt`/`BoxFloat`/`BoxBool` ops that became dead once their virtual consumers unboxed them.

---

## 5. Real Bugs & Edge Cases Caught During Bringup

Testing `escape2/` side-by-side against the full pytest suite, `--hir-refs 8`, `--hookless`, Vault, 24-module stdlib soak, TSan, `hirbench real`, self-accel QBE, and `pyperformance` caught one genuine pre-existing C++ data race and several subtle PEA invariants:

### 5.1 Bonus C++ Runtime Data Race Caught & Fixed via TSan (`paal/_rt/{eval.hh,eval.cc,hir_frames.cc}`)
- **Bug:** Under isolated TSan, `paal_hir_frameless_finish` → `paal_hir_finish_pushed` (`paal/_rt/hir_frames.cc`) resumed frames mid-function (past `RESUME`) while ignoring `!paal_rt_frame_on_thread_bytecode`. When a worker thread had not yet executed `RESUME` on `code`, `_PyCode_GetTLBCFast` returned `NULL` and `_PyEval_EvalFrameDefault` ran directly on shared `tlbc_index == 0` bytecode, racing on CPython's inline-cache specialization writes across threads (6 TSan warnings).
- **Fix:** Added `paal_rt_frame_ensure_thread_bytecode` in `paal/_rt/eval.hh` and `paal/_rt/eval.cc` to allocate thread-local bytecode via `_PyCode_GetTLBC(code)` while saving and restoring any active exception, and called it before handing off in `paal_hir_finish_pushed`.
- **Verification:** Rebuilt both normal (`tsan=False`) and isolated TSan (`tsan=True`) `_rt` extensions; `g++` and `clang++` `-std=c++20 -U__linux__ -Wall -Wextra -Werror` syntax checks pass, and isolated TSan passes **14/14 with 0 TSan reports**.

### 5.2 Notable PEA Soundness & Verifier Fixes
- **Local-backed borrow liveness across cold loop exits (`_linked_scatter_like`):** Replaced `_vid_loop_scope` with explicit `_vid_borrowed_locals` + `_local_intact_between` + write-block entry liveness checks so cold `Leave` exit blocks inside loops are never falsely treated as outside the borrow's lifetime.
- **Pre-existing virtual objects across `Resumed` blocks (`Forcing(leave=6)`):** Tracked `_resumed_blocks`, `_vid_at_resumed`, and `_vid_mutated_blocks` so a pre-existing virtual object is never re-materialized inside a `Resumed` block (overwriting an interpreter-initialized local) or left with stale fields after a non-cut spliced call mutation.
- **Recursive nested materialization refcounts (`test_no_reference_is_kept_or_dropped`):** Tracked recursively materialized nested objects (`MatRequest.is_nested_mat=True`) into `commit.py`'s `_owned_captures` closure so their ownership is released cleanly when unconsumed.
- **Non-slot managed-dict `AllocDesc`s (`make_om_default`, `make_varargs_box`):** Allowed `StoreField(slot=False)` virtualization on managed-dict instances whenever no non-rewound `VirtualRecord` snapshot is required on a kept op — eliminating `AllocInstance VarArgsBox` completely in `make_varargs_box` (keeping only `GuardFunction VarArgsBox.__init__` and the returned `BuildTuple 2`).
- **Nested constructor splice unwind (`_Spill.__init__`):** Updated `_build_snapshot_req` to unwind iteratively to the outermost (smallest `CalleeFrame` depth) clean `alloc_op.state` and made `_finalize_plan` verify `eff_op_st = sn_op.rewind_state`.
- **`minitui_pdcmark` & `http_ping` `VerifyError`s:** Fixed via `VirtualState.null_markers`, `not still_live_in_state` guard on `release_dtors`, universal `VId` ownership on `unboxed_loads` / `folded_vals` / `escaped_val_repl`, and placeholder-owner propagation in `_finalize_plan`.
- **`raytrace: Scene.render` `VerifyError`:** `_analyze_loop` cleared block folds on loop re-iteration without discarding loop-body blocks from `_skipped_cold_blocks` / `_resumed_cuts`, dropping `strip_release` on a kept `ResumedCut` prefix op. Clearing `_skipped_cold_blocks` / `_resumed_cuts` per loop iteration and validating kept `ResumedCut` prefix ops in `_finalize_plan` eliminated the error and cut `raytrace` from `116.5 ms` down to **`93.5 ms`** (`1.72x` faster than legacy `160.5 ms`).

---

## 6. Uncontended A/B Performance Results (`escape.py` vs `escape/` PEA)

All A/B comparisons were run uncontended on the same host (AMD Ryzen Threadripper 3960X, Python 3.15.3t PGO+LTO) toggling only `PAAL_ESCAPE2=0` (legacy `escape.py`) vs `PAAL_ESCAPE2=1` (new `escape/` PEA):

### 6.1 Self-Acceleration QBE Benchmark (`bench_nogc_qbe.py hir <arch> 4 5 8`)

| Target | Legacy `escape.py` | New `escape/` (PEA) | Delta |
|---|---|---|---|
| **`amd64`** | `min 2.753 s` / `avg 2.851 s`, `avg_gc 48.4 ms`, `3,266` deopts | **`min 2.737 s`** / `avg 2.868 s`, **`avg_gc 17.2 ms`**, **`1,913` deopts** | **-0.6% min**, **2.8x less GC**, **-41% deopts**, `0` errors |
| **`arm64`** | `min 3.052 s` / `avg 3.289 s`, `warm 166.1 s`, `3,774` deopts | **`min 3.038 s`** / `avg 3.290 s`, **`warm 165.2 s`**, **`3,175` deopts** | **-0.5% min**, **-0.6% warmup**, **-16% deopts**, `0` errors |

### 6.2 `hirbench` (`real`, `glue`, `glue2`, `game`)

| Suite / Highlight | Legacy `escape.py` | New `escape/` (PEA) | Delta |
|---|---|---|---|
| **`real` (19 apps) geomean (`hir/ceval`)** | `0.478x` | **`0.464x`** | **~3.0% faster geomean** |
| **`real` total warmup/compile time** | `2,773 s` | **`2,643 s`** | **-130 s faster** (`astvm` `1,163 s → 1,093 s`) |
| `real`: `minitui` | `5.88 ms` (`0.27x`) | **`5.33 ms` (`0.24x`)** | **-9.5% faster** |
| `real`: `jq` / `dataclasses` | `0.42x` / `0.45x` | **`0.39x` / `0.43x`** | Faster across object-heavy code |
| `real`: `minitui_pdcmark` (post-fix) | `min 27.40 ms` / `avg 29.13 ms` | **`min 27.03 ms` / `avg 29.05 ms`** | Faster, `0` errors |
| `glue` / `glue2` / `game`: `await_chain` | `92.9 us` | **`61.3 us`** | **`1.52x` faster** |
| `glue` / `glue2` / `game`: `ray_dc` (settled) | `358 us` | **`250 us`** | **`1.43x` faster** |
| `glue` / `glue2` / `game`: `kw_calls` | `302 ns` | **`259 ns`** | **`1.17x` faster** |
| `glue` / `glue2` / `game`: `fannkuch` | `988 us` | **`885 us`** | **`1.12x` faster** |

### 6.3 Representative `pyperformance` A/B (16 Workloads / 22 Sub-Benches, `hir direct`, L3-Pinned)

| Metric / Workload | Legacy `escape.py` | New `escape/` (PEA) | Ratio (`B/A`) |
|---|---|---|---|
| **16-workload geomean** | `1.000x` (`1,301` deopts, `7,257 KB`) | **`0.980x`** pre-fix → **`~0.970x`** post-fix (`1,252` deopts, `7,238 KB`) | **~3% faster overall**, zero regressions > 3% |
| **`raytrace`** (after `Scene.render` fix) | `160.49 ms` | **`93.50 ms`** (`med 92.18 ms`, `min 86.47 ms`, `0` errors) | **`0.58x` (`1.72x` faster!)** |
| **`scimark_fft`** | `26.14 ms` | **`23.36 ms`** | **`0.89x`** |
| **`scimark_lu`** | `7.42 ms` | **`7.07 ms`** | **`0.95x`** |
| **`pickle_pure_python`** | baseline | faster | **`0.98x`** |

---

## 7. Final Post-Cutover Verification Matrix

After deleting legacy `paal/hir/passes/escape.py`, removing the temporary `PAAL_ESCAPE2` switch from `paal/hir/passes/pipelines.py`, renaming `escape2/` → `escape/`, and promoting all 9 PEA Garden tests to strict passes:

| Verification Suite | Command / Mode | Result |
|---|---|---|
| Static checks | `make fix && make check` (`flake8`, `ruff`, `mypy`) | **Pass** — 0 issues across **748 source files** |
| Runtime build info | `_rt.get_build_info()` | Python 3.15.3t, `tsan=False` |
| Non-Linux C++ syntax | `g++` & `clang++ -std=c++20 -U__linux__ -Wall -Wextra -Werror` on `eval.cc`, `hir_frames.cc` | **Pass** (both compilers) |
| Optimization Garden | `pytest -n 20 -rxX paal/hir/tests/garden/ --hir-refs 8` | **42 passed** (0 xfailed, 0 xpassed) in 41.3 s |
| Core HIR (`--hir-refs 8`) | 9 suites (`test_escape`, `test_soa`, `test_passes`, `test_builtin_calls`, `test_resumed_bodies`, `test_meeting_bodies`, `test_pending`, `test_ctor_splicing`, `test_struct`) | **132 passed** in 5m01s |
| Hookless mode | `pytest -n 12 --hookless paal/hir/tests/test_escape.py paal/hir/tests/garden/` | **70 passed** in 3m20s |
| Vault | `pytest -n 12 paal/hir/vault/tests/` | **46 passed** in 69.2 s |
| Full HIR & runtime | `pytest -n 20 --skip-backends paal` | **2,236 passed, 1 skipped, 1 xfailed** (0 failures) |
| Backends & isolation | `pytest -n 12 paal/{qbe,mir,asm,llpy}/tests paal/hir/tests/test_{independence,lazy_imports}.py` | **1,739 passed, 162 skipped** in 1m42s |
| CPython stdlib soak | `python -m paal.tools.soak --direct-entries --jobs 12` | **24 modules, 0 differing (2 known)** in 3.5 min |
| ThreadSanitizer | Isolated `/tmp/paal-tsan-run`: `mir/tests/test_tsan.py` + `tests/test_tsan.py` (`-n 4`) | **14 passed, 0 TSan reports** |

---

## 8. Architectural Next Steps Unlocked by This Foundation

1. **First `ObjectDesc` Extensions (`ListDesc` & `DictDesc`):** Add virtual mutable `BuildList` (bounded scratch lists, fixed literals, local `append`/unpack) and `BuildEmptyDict` (constant-key scratch dicts & `**kwargs` / `DICT_MERGE` elimination across spliced calls), backed by new Garden tests.
2. **Modularizing `pea/analysis.py`:** Before adding multiple new `ObjectDesc` kinds, split `pea/analysis.py` into focused submodules (`analysis.py` CFG/loop driver, `step.py` op transfer functions, `finalize.py` abort fixpoint & plan builder).
3. **PEA-Aware Inlining & First-Class Dataclass `__replace__`:** Give call sites passing virtual/stack-local arguments and tiny accessor/`__replace__` helpers a general inlining bonus so PEA can scalar-replace across abstraction boundaries everywhere.
4. **Pure-Python Inline `DenseVec` / Adaptive Containers:** Build on dataclass field inlining + PEA to store small fixed-capacity element arrays inline on owning dataclasses (directly targeting the ~4-item `Blk.ins` regime identified in `109`), and revisit `dc.Soa` where bulk flat arrays fit.
5. **Unifying Virtual Iterators (`iters.py`) into PEA:** Over time, modeling iterators as `ObjectDesc` kinds allows virtual iterators to survive cold exits, cross spliced helper boundaries, and share the same merge/materialization machinery.
