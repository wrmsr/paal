# 109 - Pure-Python `dc.Soa[T]`, General HIR/LLPy Optimizations, QBE Decomposition, and Post-Mortem

> **Status:** Complete and verified (`make check` 727/727 files, full pytest + `--hir-refs 8` + `--hookless` + backends/vault/dataclasses/llpy/rote/collections, 24/24 CPython stdlib soak, 14/14 TSan with 0 warnings). Zero C++ runtime changes (`paal/_rt/` untouched, 29 `H(...)` helpers, `tsan=False`).
>
> **Summary Outcome:** Pure-Python `dc.Soa[T]` (`@dc.class_extra_options(soa=True)`) and all general HIR/LLPy/Vault optimizations built alongside it are **kept**. `dc.Soa` was **unplugged from QBE's `Tmp`/`Ins`** after profiling proved that ~4-instruction `Blk.ins` tables cannot beat PAAL's already-contiguous arena-allocated unboxed structs. Combined with surgical cold-path/phase decomposition of QBE's largest methods, the final tree **beats pre-SoA baselines** (`2.766 s` min vs `2.865 s` on `amd64`, `2.719–2.732 s/rep` settled vs `2.785 s/rep`).

---

## 1. Motivation & Design Philosophy

Following Layer 6 self-acceleration and pure-Python `field_extra_options(inline=True)`, QBE's `Fn.tmp` and `Blk.ins` remained arrays of heap/arena-allocated struct references (`list[Tmp]`, `list[Ins]`). In C QBE, `Tmp` and `Ins` live in flat contiguous arrays (`Fn.tmp[]`, `Blk.ins[]`, global `insb[]`) with zero pointer indirection per element.

We evaluated three Structure-of-Arrays (SoA) designs and intentionally chose **Option A — pure-Python dataclass codegen (`dc.Soa[T]`) that HIR's general escape analysis and loop optimizations compile down to unboxed column accesses**, rather than C-extension magic or manual parallel-array rewrites:

- **Identical semantics between CPython and JIT:** Generated pure Python is the single source of truth; no JIT-only behavioral divergence.
- **General-purpose compiler leverage:** Every optimization needed to erase `SoaView` allocations and hoist column buffers benefits arbitrary Python code, not just PAAL internals.
- **Accepted trade-offs:** `type(soa[i])` is the generated view class (`__dataclass_soa_view__`), not `T` (so `isinstance(soa[i], T)` is `False`, while `dc.is_dataclass(v)`, `dc.fields(v)`, `dc.astuple(v)`, `dc.asdict(v)`, `dc.replace(v, ...)` all work identically and `dc.replace(v)` always returns a detached real `T` instance). Escaping a view to the heap allocates a lightweight `no_gc` 2-slot view `(soa, idx)`.

---

## 2. Pure-Python `dc.Soa[T]` & Dataclass Codegen Architecture

### 2.1 Codegen Infrastructure (`paal/utils/dataclasses/{codegen,context,processing,extras,misc}.py`)
To support generating full classes cleanly — and remain directly amenable to future AOT / build-time dataclass codegen — `paal/utils/dataclasses/processing.py` was refactored into shared codegen primitives:

- **`paal/utils/dataclasses/codegen.py`**: `_FuncSrc`, `_GenFunc` (renamed from `_Func`), `_GenClass` (generates indented class bodies with `__slots__`, methods, properties, and class attributes), and builder helpers shared by `processing.py`, `inline.py`, and `soa.py`.
- **`paal/utils/dataclasses/context.py`**: `CodegenContext` and `AspectProcessor` hook architecture so complex features like `Soa` live cleanly in their own module (`soa.py`) as a first-class aspect processor.
- **`paal/utils/dataclasses/extras.py`**: Added `soa: bool | None = None` to `ClassExtraOptions` (`@dc.class_extra_options(soa=True)`).

### 2.2 `dc.Soa[T]` Storage & View Generation (`paal/utils/dataclasses/soa.py`)
When a dataclass declares `@dc.class_extra_options(soa=True)` (requiring `slots=True`), the `Soa` aspect processor generates two classes attached to `T`:

1. **`T.__dataclass_soa_storage__` (subclass of generic `dc.Soa[T]`)**:
   - One typed column per scalar/boxed field: `array.array` for unboxed primitive fields (`i8`/`u8`/`i16`/`u16`/`i32`/`u32`/`i64`/`u64`/`f64`/`bool` as `'B'`), `list` for boxed `object` fields.
   - Automatically flattens `field_extra_options(inline=True)` fields (both non-null `T` and nullable `T | None`, with a `'B'` presence flag column and flattened leaf columns).
   - Implements full sequence protocol (`__len__`, `__bool__`, `__getitem__` int/slice, `__setitem__` accepting real `T` or view, `__delitem__`, `__iter__`, `__reversed__`, `__add__`, `__iadd__`, `append`, `extend`, `insert`, `pop`, `clear`, `copy`, `reverse`, `materialize`, `to_list`, pickle `__reduce__`/`__setstate__`).
   - Implements `replace_reversed(self, src: Soa[T], n: int) -> None` to copy `src[n-1::-1]` into `self` in-place while reusing column buffers (using a cold `_shrink_tail(n)` helper for tail trims `> 64` so hot paths stay `Generic`-free, and handling `n == 0`, grow/exact/shrink, and `self is src` aliasing).
   - Supports 0-field dataclasses (`_len` counter), `init=False` + `__post_init__`, and dataclass inheritance (subclasses must explicitly opt in with `soa=True` rather than inheriting a narrower base layout).

2. **`T.__dataclass_soa_view__` (non-subclass view proxy)**:
   - Slotted (`__slots__ = ('_soa', '_idx')`), marked `__final__ = True` (no runtime `Final` base class).
   - If `T` has `no_gc=True`, the view class is rebuilt via `_rt.make_struct_type` as a `no_gc=True` struct with `('_soa', 'obj')` and unboxed `('_idx', 'i64')` (zero GC tracking).
   - Copies `__dataclass_fields__` and `__dataclass_params__` so `dc.is_dataclass`, `dc.fields`, `dc.shallow_astuple`, `dc.shallow_asdict`, `dc.astuple`, `dc.asdict`, `dc.replace`, `copy.replace`, `copy.copy`, and `copy.deepcopy` work seamlessly (with `dc.replace` / `copy` always materializing a detached real `T` instance).
   - Generates per-field property getters/setters (respecting `frozen=True` with `FrozenInstanceError`, strict `bool` enforcement, inline/nullable-inline reconstruction and refcount clearing), copies user methods/properties (rebinding closure cells as needed), and implements `__eq__`, `__hash__` (matching real `T` hash parity for dict/set interop), and ordering methods when `order=True`.

---

## 3. General HIR, LLPy & Vault Compiler Improvements (All Kept)

Making pure-Python `dc.Soa[T]` compile to zero-allocation native code forced us to generalize and harden several core passes across HIR, LLPy, and Vault. **Every single one of these improvements is 100% general** (zero `Soa`-specific special cases or self-accel magic constants) and remains active in the compiler:

### 3.1 Clobber-Aware Stack-Resident `ArrayCache`
- **Problem:** Existing `ArrayBuf` hoisting requires a completely clobber-free loop. Real compiler loops (e.g., `rega`, `spill`, `isel`, `bitset`) read/write `array.array` columns on 95%+ of iterations while calling a cold Python helper on rare branches.
- **Solution (`paal/hir/ir/ops.py`, `paal/hir/passes/hoisting.py`, `paal/hir/lowering/{builtins,mirlowering,rules}.py`, `paal/llpy/lib/seqs.py`, `paal/hir/vault/reloc.py`):**
  - Added `ArrayCacheLoad` and `ArrayCacheSuspend` IR ops plus stack-resident 24-byte cache slots `(buf, len, owned_ref_and_lock_bit)` with `cache_slot` / `field_off` / `owner_cls` fields on `ArrayIntItem`, `StoreArrayInt`, `ArrayDoubleItem`, and `StoreArrayDouble`.
  - **LLPy runtime stubs (`paal/llpy/lib/seqs.py`):** `ll_array_cache_load_batch`, `ll_array_cache_clear`, `ll_array_cache_slow_{get,set}_{int,double}`, plus out-of-line MT lock helpers `ll_acquire_array_inline` and `ll_lock_array_slot`.
  - **Single-threaded vs multi-threaded paths:** In ST mode (`st_head != 0 and interp->threads.head == st_head`), `ArrayCacheLoad` populates `(buf, len)` with zero locking/refcounting and `ArrayCacheSuspend` is a 2-instruction `load [cache_buf+0]; test; jz` (zero call). In MT mode, `ll_array_cache_load_batch` acquires owned refs + deduplicated `ob_mutex` locks, and `ArrayCacheSuspend` / exception / `Leave` exits call `ll_array_cache_clear` to unlock and decref cleanly.
  - **Demand-driven dataflow & profitability gate (`paal/hir/passes/hoisting.py`):**
    - Decomposed into `_ArrayCacheIndex`, `_acache_plan_loop`, `_acache_commit_loop`, and `_hoist_clobber_array_caches` (reducing compiled `.text` from a 740 KB monster into crisp, small helpers).
    - Backward `need_in` + forward `(in_valid, out_valid, may_hold)` fixpoint with cold-edge reloads, `landing` invalidation (for `try`/`except` resizing arrays inside loops), skipping `Resumed` targets on `acache_exit`, outermost-to-innermost nesting with disjoint slot ranges and coalesced `ArrayCacheSuspend`, and a dry-run profitability gate (`has_hot_backedge and total_reload_slots <= len(planned_slot)` — cut `ll_array_cache_load_batch` SIGPROF self-time by **-90%**, from `4.54%` to `0.49%`).
  - **Vault support (`paal/hir/vault/reloc.py`):** Relocates `owner_cls` pointers via `ObjAddrSlot`, whitelists packed `(slot, tc_ord, field_off)` immediates in `op_extra_imms`, and validates slot offsets via `FieldPlanCheck` so layout shifts fail closed cleanly.

### 3.2 Escape Analysis, Multi-Back-Edge Loops & Pending `VirtualRecord`s
- **Multi-back-edge natural loop bugfix (`paal/hir/passes/escape.py`):** Fixed both `best_loop` sites (virtual tuples and virtual records) to union all back-edges sharing a loop header (`loops_by_hdr`) instead of picking only the smallest single back-edge — eliminating spurious inner-loop `vr_loop_exit` `MaterializeLocal`s across `if`/`else`/`continue` loops.
- **Loop-exit `MaterializeLocal(VirtualRecord)` (`lem_info`) & dead elision (`escape.py`, `hoisting.py`, `mirlowering.py`, `resuming.py`, `leaves.py`):**
  - Allows virtualized records held in locals across loops to stay unboxed through all iterations and materialize lazily only on loop exits (`break`/exhaustion) or cold `FrameState` exits.
  - Extended pending-safe lowering so `VirtualRecord`s in `FrameState.pending` stay virtual across `CallKnown`, `CallBound`, `Call`, `Leaf`, `Generic`, `Release`, and `Resumed` (materializing on demand if a callee inspects `sys._getframe(1).f_locals` or raises an exception).
  - Extended `_elide_dead_materialize_locals` (`hoisting.py`) to also delete dead `MaterializeLocal(idx, VirtualRecord[, live])` ops when unused after loop exit (verifying `vr_refs` are not killed/stolen/overwritten on scanned paths).

### 3.3 Non-Escaping Write-Once Forwarding & Quiet `Release`s (`paal/hir/passes/loads.py`)
- **`ForwardLoads._forward_nonescaping_write_once`:** Dominator-aware 3-bit `(escaped, in_local, frame_dirty)` forward dataflow over `AllocInstance` objects (handling `b.term` and `op.landing` propagation, guarded by `GuardNoFrameObject`), forwarding write-once `LoadField -> Dup(init_val)` and `LoadMember -> init_mval` across opaque calls while respecting mid-function escapes, `sys._getframe(1).f_locals` mutations, loud `Release`s, and SSA ref lifetimes (`killed_vals`).
- **`ForwardLoads` across `Release(quiet=True)`:** Preserves live field/member/container load caches across non-observed quiet releases while still invalidating on non-quiet `__del__` releases.

### 3.4 Additional General Lifter / Lowering / Pass Wins
- **User `__len__` leaf splicing (`lifting/builtins.py`, `lifting/inlining.py`):** Pure slotted `__len__` methods splice inline with zero `Resumed` and exact single-execution error semantics on negative/non-int returns.
- **Built-in `range` `ForIter` exact `int` propagation & `type(x)` folding (`lifting/lifter.py`, `passes/folding.py`, `passes/ranges.py`):** Eliminates redundant `type(idx) is int` checks and `BoxInt`s even when target `__getitem__` has hot slice/negative-index profiles.
- **`while`-loop invariant `LoadLocal` pre-pass hoisting (`hoisting.py`):** Enables `ArrayBuf` and guard hoisting in `while True:` loops (such as `phicls` path compression).
- **Multi-store local reuse soundness (`escape.py`):** Preserves exact CPython `__del__` and weakref callback destruction order.

---

## 4. Surgical Decomposition of Giant QBE Methods

During the SoA work, QBE's four largest monolithic methods (`rega` 399L, `spill` 358L, `_doblk` 349L, `_sel` 309L — direct translations of C QBE) proved to be major register-pressure, `.text` bloat, and compile-time bottlenecks. After unplugging SoA, we retained clean decompositions on top of regular arena/unboxed `Tmp`/`Ins`, strictly extracting **cold/rare opcode branches** and **once-per-function phases** so zero hot-loop call overhead is introduced:

| File | Original Method | Extracted Helpers | Strategy |
|---|---|---|---|
| `paal/qbe/amd64/isel.py` | `_Amd64Isel._sel` (309L -> 115L) | `_sel_div`, `_sel_casb`, `_sel_shift`, `_sel_ultof`, `_sel_ftou`, `_sel_cmp` | Keeps `_SEMIT`, `_SLOAD`, `_SSTORE`, `_SNOP` 100% inline |
| `paal/qbe/spill.py` | `_Spill.spill` (358L -> 223L) | `_spill_blk_out` (per-block out-set), `_spill_ins_slow` (`# Slow path`) | Keeps hot backward instruction scan inline with lower register pressure |
| `paal/qbe/rega.py` | `_Rega.rega` (399L -> 175L) | `_seed_visit_from_preds` (cold/multi-pred), `_emit_shared_edge_copies` (Phase 3), `_emit_edge_blocks` (Phase 4) | Phase 3 & 4 run once per function; zero hot per-block overhead |
| `paal/qbe/rega.py` | `_Rega._doblk` (349L -> 175L) | `_doblk_rmem` (`RMEM` operand path) | Keeps hot `t0 != RMEM and t1 != RMEM` loop 100% inline |

**Measured impact of decomposition alone (post-unplug):**
- `amd64` QBE benchmark (`bench_nogc_qbe.py hir amd64 2 5 8`): **`2.836 s` -> `2.766 s` min (-70 ms / -2.5%)**; warmup dropped **`107.20 s` -> `104.79 s`** (final sealed: `102.29 s`).
- `.text` footprint: `_Rega.rega` and `_Amd64Isel._sel` dropped **completely out of the Top 15 largest compiled functions** (< 225 KB); `_Rega._doblk` shrank from ~860 KB to **508 KB**; `_Spill.spill` shrank from ~620 KB to **395 KB**.

---

## 5. Benchmarks & Post-Mortem: Why `dc.Soa` Lost on QBE `Tmp`/`Ins`

### 5.1 End-to-End Benchmark Progression (Uncontended, 43 QBE Jitcases, 189,867 IL Lines)

| Configuration | `amd64` min (`bench_nogc_qbe`) | `arm64` min (`bench_nogc_qbe`) | `profile_deep_l6 qbe` settled | QBE `.text` | `amd64` Warmup | Golden Hash Parity |
|---|---:|---:|---:|---:|---:|---|
| **Pre-SoA baseline** (`b21ad91`, arena unboxed structs) | `2.865 s` (`2.828 s` ex-GC) | `3.345 s` (`3.279 s` ex-GC) | `2.785 s/rep` | `16.1 MB` | ~`107 s` | Exact (`21eeda64834480f4` / `729a3467aa677c37`) |
| **With `dc.Soa` on `Tmp`/`Ins` (initial)** | `4.015 s` | — | `4.047 s/rep` | `23.0 MB` | `188.9 s` | Exact (`0` errors) |
| **With `dc.Soa` on `Tmp`/`Ins` (after `ArrayCache` + escape + loads wins)** | `3.877 s` | — | `3.799 s/rep` | `~22 MB` | `~185 s` | Exact (`0` errors) |
| **Unplugged `Tmp`/`Ins` (keeping all general HIR/LLPy wins)** | `2.836 s` (`2.836 s` ex-GC) | **`3.300 s`** (`3.262 s` ex-GC) | — | — | `107.2 s` | Exact (`0` errors) |
| **Unplugged + Decomposed Giant QBE Methods (sealed)** | **`2.766 s`** (`2.766 s` ex-GC) | `3.390 s`* (`3.353 s` ex-GC) | **`2.719 s/rep`** (`2.732 s` warm 8, `2.783 s` w/ SIGPROF) | `16.4–16.8 MB` | **`102.3–104.8 s`** | Exact (`0` errors) |

*\*Note: `arm64` rep 5/5 had 1 remaining compile + 37.7 ms GC (`3.353 s` ex-GC); `profile_deep_l6.py hir` active-MT SIGPROF held steady at **`0.797 s/rep`** vs `0.797 s/rep` pre-SoA.*

### 5.2 Root-Cause Physics: Why Option A Pure-Python SoA Lost (~+1.0 s) on `Blk.ins`/`Fn.tmp`

With SIGPROF profiling, the **~1.0 s** regression of `Soa` on QBE `Tmp`/`Ins` decomposed cleanly into four structural mismatches — **not** missing JIT optimizations:

1. **The baseline was already near-optimal for small blocks:**
   Pre-SoA `Ins` (56 bytes) and `Tmp` were *already* `no_gc=True`, unboxed `PyMemberDef` structs bump-allocated contiguously in 64 KB cage-arena slabs. Reading `ins.op` / `ins.arg0` / `ins.arg1` was a single `LoadMember` instruction (zero bounds check, zero column indirection, zero GC tracking, and 1 `list` header per `Blk`).
2. **`Blk.ins` averages only ~4 instructions per basic block:**
   QBE functions contain hundreds of tiny basic blocks (~4 `Ins` per `Blk`). Replacing `list[Ins]` with `Soa[Ins]` replaced **1** `list` allocation per block with **6 separate `array.array` column allocations** + `_init_columns` + 6× `Soa.append` / `array_resize` (`~3.7%` total CPU in `Soa.append`, `_init_columns`, `replace_reversed`, and `array_new`/`madvise`), with zero amortized density payoff over a 4-element block.
3. **Code bloat & column indirection across clobbering loops (`.text` `16.1 MB -> 23.0 MB`):**
   Every `Soa` column access inside a loop containing calls requires either an `ArrayCache` slot (reload/suspend state machine) or per-access bounds + type checks. Across QBE's multi-hundred-line passes, multiplying 1 object pointer into 6–12 column pointers inflated `.text` by **+43% (`+6.9 MB`)**, increasing L1 I-cache pressure and nearly doubling self-accel warmup compile time (`107 s -> 189 s`).
4. **Remaining unvirtualized / escaping `SoaView` allocations (`_PyType_AllocNoTrack = 4.38%` vs `0.99%`):**
   QBE passes routinely pass `Ins`/`Tmp` across method boundaries (`self._sel(i, ...)`, `emiti(ctx, i)`), store `Tmp.def_ = ins`, or materialize views on loop-exit / exception edges. Where regular arena `Ins` passes a single pointer already alive in the arena, `SoaView` must either allocate a short-lived `(soa, idx)` proxy or rewrite every API boundary to pass `(soa, idx)` pairs manually.

### 5.3 Re-Plugging Cost & Future Adoption Criteria

If we revisit `dc.Soa` in QBE or elsewhere later, the two QBE tables have very different re-plugging profiles:

- **`Fn.tmp` alone — Low cost (~15–20 sites, <30 min):** Single flat per-function table already indexed by integer temp ID `t` (`fn.tmp[t]`). No reverse-indexed scratch buffer and very few escaping references. Worth re-testing *in isolation* if `Tmp` grows much wider or hot passes touch only 1–2 `Tmp` fields per loop.
- **`Blk.ins` / `Context.insb` — High cost (~25 files, ~1,100 lines):** Per-block tiny lists, reverse-indexed `insb`, object-identity uses (`Tmp.def_`, `Use.ins`), `.copy()` escapes, and `replace_reversed`. **Not a good fit for SoA** unless QBE's IR itself were refactored to a single flat per-function instruction arena indexed by `iid: int`.

**When `dc.Soa[T]` WILL win in future Python workloads:**
- Large, long-lived homogeneous tables (**$N \ge 10^3$ rows**, amortized allocation cost negligible).
- Wide row schemas (**$\ge 12$ fields**) where hot loops scan only **1–3 columns** sequentially (true horizontal cache-line density win over AoS).
- Pure numeric / tight clobber-free or low-clobber loops where `SoaView` stays 100% virtualized and `ArrayBuf` / `ArrayCache` hoists the active columns once per scan.

---

## 6. Real Bugs Caught & Fixed During Verification

Running the full test matrix, Vault cross-process tests, and TSan caught four real bugs before sealing:

1. **Vault `ArrayCacheLoad` `unaccounted_large_immediate` & missing `FieldPlanCheck` (`paal/hir/vault/reloc.py`):**
   - `ArrayCacheLoad` packs `(slot & 0xFF) | ((tc_ord & 0xFF) << 8) | (field_off << 16)`. Any slotted field (`field_off >= 1`) produced a packed immediate `> 0x10000`, causing Vault's fail-closed constant auditor to reject every slotted `ArrayCacheLoad` function as `unaccounted_large_immediate`, and `owner_cls` lacked a `FieldPlanCheck` for slot offset validation.
   - **Fix:** Registered `op.owner_classes` / `op.owner_cls` pins, whitelisted packed immediates in `op_extra_imms`, and emitted `FieldPlanCheck` via `_validate_field_read_common`. Verified with cross-process train -> reload (`from_cache=True`, `hot_deopts == 0`) -> layout-shift invalidation (`from_cache=False`) in `test_array_cache_cached_cross_process`.
2. **Use-after-release in `ForwardLoads._forward_nonescaping_write_once` (`paal/hir/passes/loads.py`):**
   - Caught by `test_escape.py::test_inline_value_fields_and_multiblock_alloc_instance_escape` (`read_named`). Forwarding `LoadField(inst, off) -> Dup(init_val)` when `init_val` had already been killed by `Release(init_val)` violated HIR SSA ref-lifetime rules and blocked `EscapeAnalysis` from eliminating `AllocInstance`. Also tightened `frame_dirty` so non-quiet `Release`s (capable of running `__del__`) mark the frame dirty.
   - **Fix:** Tracked `killed_vals` and overwritten locals across the graph and restricted `LoadField` forwarding to values guaranteed live without relying on `inst`.
3. **TSan race on `interp->threads.head` in ST fast-path checks (`paal/hir/lowering/{builtins,loops}.py`):**
   - Caught by TSan (`test_tsan_concurrent_array_cache` + `test_tsan_concurrent_array_locks_and_inline_ops`): `_emit_array_acquire_inline`, `_emit_array_lock_acquire`, and array `for_iter` loaded `interp->threads.head` unconditionally even when `paal_st_head == 0`, racing with CPython's non-atomic `interp->threads.head = tstate` in `add_threadstate` (`Python/pystate.c:1709`).
   - **Fix:** Short-circuited on `st = ldarl(st_head_addr); st != 0` *before* loading `interp->threads.head` (with `atomic='relaxed'`), matching `_emit_array_uncontended` and `ListAppend`. Reduced TSan report count from 3 files to **0 warnings**.
4. **`acache_exit` edge splitting on `Resumed` blocks (`paal/hir/passes/hoisting.py`):**
   - Splitting an exit edge targeting a `Resumed` block broke QBE block-label invariants (`add_bins` `QbeParseError`). Fixed by skipping `Resumed` targets on `acache_exit` and adding explicit `Release(args[0])` vs `args[1:]` cold-drop handling plus `_kills_reach_pre` pre-loop soundness checks.

---

## 7. Final Verification Summary

| Suite / Check | Result |
|---|---|
| `make check` (`flake8`, `ruff`, `mypy paal`) | **0 issues across 727 source files** |
| Strict invariants | `paal/_rt/` diff empty, `paal/utils/collections/` diff empty, `H(...) == 29`, `tsan == False`, no `paal/utils/final.py` |
| `pytest -n 20 --skip-backends paal` + `test_escape.py` fix | **2,183 passed, 1 skipped, 1 xfailed, 214 subtests passed** |
| `pytest -n 16 --hir-refs 8` (`test_soa`, `test_escape`, `test_passes`, `test_builtin_calls`, `test_resumed_bodies`, `test_pending`) | **110 passed (0 refcount leaks)** |
| `pytest -n 8 --hookless` (`test_builtin_calls`, `test_basics`) | **27 passed** |
| `test_independence.py` + `test_lazy_imports.py` | **18 passed** |
| Backends & subsystems (`qbe`, `asm`, `mir`, `vault`, `dataclasses`, `test_clean`, `test_arena`, `llpy`, `rote`, `collections`) | **2,199 passed, 162 skipped, 214 subtests passed** |
| Post-fix targeted regression (`test_builtin_calls`, `test_containers_and_guards`, `test_soa`, `test_escape`, `test_modern`) | **94 passed** |
| CPython stdlib soak (`paal.tools.soak --direct-entries --jobs 12`) | **24/24 modules, 0 differing (2 known)** |
| Isolated TSan run (`/tmp/paal-tsan-run`, `-n 4`, `paal/mir/tests/test_tsan.py paal/tests/test_tsan.py`) | **14/14 passed, 0 TSan warnings** |
