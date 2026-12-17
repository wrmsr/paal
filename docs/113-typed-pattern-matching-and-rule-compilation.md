# 113 - Typed Pattern Matching, Decision-Tree Compilation, and OpTraits for HIR

> **Status:** Implemented and migrated across `paal/hir` (`OpTraits`, `paal/hir/matching/`, `FoldConstants`,
> `AnalyzeIntRanges`, `Lowerer._op`, `_fuse_set_ops`, and PEA `_Stepper._step_op`). Zero build steps required;
> positioned for future build-time AOT `.py`/`.pyc` emission via `CompiledSource.render_aot_module()` and
> `PrebuiltLoader`.

## 1. Overview & Motivation

As `paal/hir` grew to 196 concrete `Op` classes and ~75k LOC, five recurring species of large procedural `if`/`elif`
chains accumulated across passes and lowering:

1. **Species A (Flat op-class dispatch):** `Lowerer._op` (`mirlowering.py`, 59 `elif isinstance(op, ...)` branches,
   29,384 B of bytecode).
2. **Species B (Tree/peephole rewrites):** `FoldConstants._step` (`folding.py`, 36 `elif isinstance` rule families,
   25,464 B of bytecode).
3. **Species C (Effectful multi-op block fusions):** `_fuse_strings_and_bytes` (`folding.py`) and `_fuse_set_ops`
   (`escape/fusions.py`), each duplicating def-use indexing, `FrameState` drop checks, refcount-kill scanning, and
   `state.drops` scrubbing.
4. **Species D (Dataflow transfer functions):** `AnalyzeIntRanges.run` (`ranges.py`, 24 `elif isinstance` branches,
   11,134 B of bytecode) and PEA `_Stepper._step_op` (`escape/pea/stepping.py`, 52 op handlers across 5 >4 KB methods,
   with `_step_op` alone at 16,666 B).
5. **Species E (Op-class property/trait tables):** large `isinstance(op, <tuple of 20..172 ops>)` checks duplicated
   across `guards.py`, `hoisting.py`, `folding.py`, `refcounts.py`, `loads.py`, `escape/common.py`,
   `escape/pea/stepping.py`, and `mirlowering.py`.

Beyond maintainability, monolithic >4 KB functions cannot self-accelerate under `DEFAULT_SELF_MAX_BYTECODE = 4096`
([docs/111](111-live-self-acceleration.md)), and `isinstance(op, 172_op_tuple)` runs 16.4x slower than `type(op) in
frozenset` on CPython 3.15.3t.

---

## 2. Architecture

### 2.1 Dense `OP_ID` & Consolidated `OpTraits` (`paal/hir/ir/traits.py`, `optraits.py`)

- `Op.__init_subclass__` (`paal/hir/ir/ops.py`) assigns every concrete `Op` subclass a contiguous dense `OP_ID: int`
  (`0..195` across all 196 concrete `Op` classes, including `BuildDict`, `VirtualList`, and `VirtualDict`) and
  `TRAITS: OpTraits` (`enum.IntFlag`). External ops such as `Record` (`profiling/recording.py`) declare
  `TRAITS = OpTraits.NON_CLOBBERING` directly on the class.
- `paal/hir/ir/optraits.py` centralizes op-class membership sets as immutable O(1) `frozenset[type[Op]]` tables plus
  `OP_TRAITS_MAP: frozendict[type[Op], int]`, `op_traits()`, and `has_op_trait()`:
  - **Core IR / Escape / Guard traits:** `NON_CLOBBERING_IR_OPS`, `NEVER_NONE_OPS`, `BOX_UNBOX_BARRIER_OPS`,
    `DEAD_PURE_OPS`, `CAN_LEAVE_OPS`, `VIRTUAL_OP_SET`, `VIRTUAL_LOOP_ITER_SET`, `DEFINITELY_NON_NULL_OPS`,
    `NON_ESCAPING_USE_OPS`, `LIST_MUT_OPS`, `DICT_MUT_OPS`, `SET_MUT_OPS`, `ARRAY_MUT_OPS`.
  - **Consolidated pass traits (retiring ~450 lines of duplicated tuples across `refcounts.py`, `loads.py`,
    `hoisting.py`, `folding.py`, and `pea/stepping.py`):** `FRESH_OWNED_OPS`, `FRESH_UNIQUE_ALLOC_OPS`,
    `NON_NULL_DEF_OPS`, `PROVES_NON_NULL_ARG0_OPS`, `BORROW_ONLY_OPS`, `BORROWING_ARGS_OPS`, and `INIT_PURE_OPS`.

### 2.2 Core Matching & Compilation Engine (`paal/hir/matching/`)

Built strictly self-contained (zero reuse of `paal/utils/dataclasses/` codegen, zero imports of `paal/utils/inject.py`,
zero `inspect.getsource` / filesystem reads so zipimport remains safe):

- **`patterns.py` (Layer 2B foundation):**
  - Identity-hashed typed `Var[T]` tokens (`var('x', ConstInt)`).
  - Compact zero-dict `@dc.class_struct_options(no_gc=True)` `Match` container with unrolled 1..4 identity lookup and
    cold `_match_getitem_slow` helper so HIR splices `Match.__getitem__` and PEA eliminates `Match` allocations.
  - Reusable active-pattern `Extractor[InT, OutT]`; `STRIP_DUP` sets `identity_unless_type=Dup` so codegen emits
    `_ext(v) if type(v) is Dup else v` (zero call/loop on the 95%+ non-`Dup` path, keeping generated matchers `[FL]`
    frameless).
  - Immutable `Pat` AST (`AnyPat`, `TypePat`, `ConstPat`, `InPat`, `OpPat`, `ExtractPat`, `OrPat`, `PredPat`) and
    annotation markers (`ValEq`, `ValIn`, `ObjIs`, `ConstOf`, `RepIs`, `AttrEq`, `AttrIs`, `AttrIn`, `Pred`).
- **`rules.py` (Layer 2C-on-2B & composable `RuleSet`):**
  - Immutable `Rule` and `RuleSet[CtxT, ResT]` (`empty`, `of`, `+`, `with_rule`, `without_group`, `without_name`,
    `filter`, `ordered_rules`).
  - Local `RuleBuilder[CtxT, ResT]` supporting Layer 2C `@rb.on` (inspecting runtime annotations via
    `typing.get_type_hints(..., include_extras=True)`), Layer 2C-on-2B `@rb.match(pat)` (fail-closed validation of
    handler parameter names against pattern `Var`s), Layer 2B `rb.add(pat, fn)` (`Match` or direct), and `rb.dispatch`.
- **`tree.py` (Maranget-style decision-tree compiler):**
  - Expands `commutative=True` and `OrPat`, buckets by exact root class while preserving strict global priority order
    across overlapping wildcard/superclass rules, and factors mutually exclusive `TypeTest`/`ValTest(eq|is)`
    discriminators into `SwitchNode` and shared guards into `GuardNode` with exact `None`-backtracking.
- **`codegen.py` (Standalone AOT-ready Python emitter):**
  - Emits deterministic per-root matcher functions plus a SHA-256 `fingerprint` (`CompiledSource`).
  - Zero-wrapper `direct_sym` passthrough whenever a root bucket is a single unconditional `(ctx, op)` rule.
  - `render_aot_module()` renders a standalone, importable `# @omlish-generated` `.py` module exposing `FINGERPRINT`,
    `RULE_NAMES`, `DISPATCH: frozendict`, and `FALLBACK`. Fails closed on local/closure bindings.
- **`runtime.py` (Clean-heap runtime & `PrebuiltLoader` hook):**
  - `compile_matcher(ruleset, *, trace=False, prebuilt=None) -> CompiledMatcher` checks `PrebuiltLoader.try_load()`
    against `fingerprint` first, then falls back seamlessly to runtime compilation with zero build steps required.
  - Materializes generated functions into a `sys.modules`-registered `types.ModuleType` (`paal.hir.matching._gen.*`)
    instead of closure-bound functions so HIR gets `DepSet`-watched `GuardGlobal`s (0 hot-path instructions), `[FL]`
    frameless entries, and inline handler splicing.
  - **Scratch-thread heap isolation (`paal-scratch`):** When `compile_matcher` runs on a `paal-scratch` thread on a
    cache miss (or with `trace=True`), `_materialize_module` compiles into an ephemeral `ModuleType` without pinning it
    into `sys.modules` or `_MOD_CACHE`, preventing cross-thread GC-heap leaks (`test_clean.py`).
  - `CompiledMatcher.table` is a lock-free `frozendict[type, Callable]` (inline probe-0 lookup under HIR).
  - Default matchers/tables (folding, ranges, core lowering, and PEA stepping) are warmed on the clean heap in
    `warm_compiler()` (`paal/hir/runtime/compiling.py`).
- **`fusions.py` (Species C effectful block-fusion harness):**
  - Factors out `UseIndex`, `is_single_kill_op`, `state_mentions_non_drop`, `find_sole_kill_index`,
    `scrub_drops_in_range`, `scan_graph_uses`, `remove_ops_in_order`, `FusionContext`, `FusionRule`, `FusionRuleSet`
    (`frozendict` producer dispatch), and `run_fusions`.

---

## 3. Migrations & Bug Fixes

1. **`OpTraits` consolidation:** Retired duplicated op tuples across `guards.py`, `hoisting.py`, `escape/common.py`,
   `folding.py`, `mirlowering.py`, `refcounts.py`, `loads.py`, and `escape/pea/stepping.py` (~675+ lines and ~300
   unused op imports removed across the pass pipeline).
2. **`FoldConstants` (`foldrules.py`, `folding.py`):** 36 rewrite families split into 5 composable `RuleSet` groups
   (`identity`, `arith`, `box`, `guard`, `container`), including Opt 3.1 `IsSame` fresh-alloc-vs-const
   (`FRESH_UNIQUE_ALLOC_OPS`, `commutative=True`) and disjoint-immutable-type rules, plus `BytesSliceToIntFusion` and
   `StrOrdItemFusion` on `fusions.py`, zero-kwargs `FoldCtx.emit_const_*` helpers, and ctor-injectable
   `FoldConstants(rules=..., matcher=..., fusions=...)`. `FoldConstants._step` shrank from **25,464 B -> 2,930 B**
   (-88.5%).
3. **`AnalyzeIntRanges` (`rangerules.py`, `ranges.py`):** 24 transfer/elision rules split into 6 groups (`consts`,
   `structs`, `box`, `loops`, `arith`, `stores`; including Opt 3.5 `StructPackInto` arg slicing; 24/28 buckets
   direct-passthrough), ctor-injectable `AnalyzeIntRanges(rules=..., matcher=...)`, and `_narrow_from_pred` extracted.
   `AnalyzeIntRanges.run` shrank from **11,134 B -> 3,888 B** (-65.1%).
4. **`Lowerer._op` (`corerules.py`, `mirlowering.py`, `rules.py`):** 59 core op handlers (including `VirtualList` and
   `VirtualDict`) migrated to 10 groups (59/59 direct-passthrough) and merged with `@lowers(...)` into one unified
   lock-free `frozendict` of all 196 HIR ops (`default_lower_table()`, automatically version-invalidated if external
   modules like `recording.py` register new `@lowers` rules). Ctor-injectable `Lowerer(..., rules=..., matcher=...)`.
   `Lowerer._op` shrank from **29,384 B -> 1,860 B** (-93.7%).
5. **PEA Stepping (`escape/pea/steprules.py`, `escape/pea/stepping.py`):** Migrated all 52 PEA stepping op handlers
   out of `_Stepper` into 7 composable `RuleSet` groups (`allocs`, `lifecycle`, `locals`, `guards`, `reads`, `writes`,
   `tuple2`; **52/52 direct-passthrough**) with ctor-injectable `_Stepper(..., rules=..., matcher=...)`.
   - Eliminated 4 monolithic helper methods (`_try_fold_write` 14,710 B, `_try_fold_query_or_guard` 13,192 B,
     `_try_fold_read` 5,344 B, `_try_fold_tuple2_consumer` 3,526 B) and extracted `_unwind_ctor_state` /
     `_collect_pending_locals` from `_build_snapshot_req` (5,628 B -> 3,354 B).
   - `_Stepper._step_op` shrank from **16,666 B -> 554 B** (-96.7%, **30.1x smaller**); **100% of every method in
     `stepping.py` (max 3,628 B) and `steprules.py` (max 2,796 B)** now fits under `DEFAULT_SELF_MAX_BYTECODE = 4096`.
   - Added a `if ctx.analyzer.dtor_cap_owners:` fast-guard before `_note_post_capture_nofin` in `_step_guard_type` and
     `_step_unbox_scalar`, skipping a hot call on 99.9% of graphs and allowing `pea.GuardType` to compile `[FL]`
     frameless directly.
6. **`_fuse_set_ops` (`escape/fusions.py`):** Refactored into `SetIorSubFusion` + `SetAndLenFusion` on
   `paal/hir/matching/fusions.py`.
7. **Bug fixes caught during migration & merge:**
   - **PEA + spliced-callee resume refcount bug (`paal/hir/lowering/resuming.py`):** Exercising Layer 2B `Match`
     (`VirtualRecord` with an owned `Dup` capture passed into a spliced callee) under `--hir-refs 8` uncovered a
     double-close bug in `CalleeResumer._finish_pushed`: `state.drops` values still live on entry to
     `outermost.resumed` were closed in `_finish_pushed` and again on normal return. Fixed by partitioning
     `state.drops` into `(callee_drops, caller_drops)` using edge-accurate SSA `Phi` liveness (also traversing
     `VirtualList` and `VirtualDict` in `_operands_use`).
   - **`FoldConstants` `MUTATED_OP` `live_unboxes` barrier fix (`paal/hir/passes/folding.py`):** Previously,
     `res is MUTATED_OP` `continue`d past the `live_unboxes.clear()` barrier check at the bottom of `_step`. Fixed so
     in-place mutations on barrier/clobbering ops clear `live_unboxes` before continuing (`test_fold_mutated_barrier_clears_live_unboxes`).

---

## 4. Benchmarks (Detached A/B: `431558d` vs Working Tree)

**Machine & Build:** AMD Ryzen Threadripper 3960X (24C/48T), Linux 6.8.0-138-generic, CPython 3.15.3t (PGO + LTO),
identical `paal/_rt.cpython-315t-x86_64-linux-gnu.so` copied into a detached worktree of `431558d` (`base`).

### 4.1 Bytecode Size vs `DEFAULT_SELF_MAX_BYTECODE = 4096`

| Function | `431558d` (base) | New | Shrinkage | Fits 4 KB self-accel cap? |
|---|---:|---:|---:|:---:|
| `FoldConstants._step` | 25,464 B | 2,930 B | -88.5% (8.7x) | No -> **Yes** |
| `AnalyzeIntRanges.run` | 11,134 B | 3,888 B | -65.1% (2.9x) | No -> **Yes** |
| `Lowerer._op` | 29,384 B | 1,860 B | -93.7% (15.8x) | No -> **Yes** |
| `PEA _Stepper._step_op` | 16,666 B | 554 B | -96.7% (30.1x) | No -> **Yes** |
| `PEA _Stepper` methods > 4 KB | 5 methods | **0 methods** | 100% under cap | No -> **Yes** |

### 4.2 Offline Self-Compile Parity (`x/selfcompile.py --pkg paal/mir --arch amd64 --jobs 1 --top 0`)

- **Exact codegen parity:** 341/341 compiled (100.0%), 0 refused, 0 errors, `1373.8 amd64 KB`, `12464 typed (1464 Leaf)`,
  `2823 Generic` on both `431558d` and new.
- **`hir_passes` (`ceval`):** `2.243 s` -> `1.906 s` (**-15.0%** across the entire 12-pass HIR pipeline purely under
  `ceval`, reflecting `FoldConstants`, `AnalyzeIntRanges`, PEA `steprules.py`, and consolidated `OpTraits`).
- **`lower` (`ceval`):** `2.447 s` -> `2.302 s` (**-5.9%**).

### 4.3 Per-Stage Pass & Lowering Latency (`ceval` and 4 KB-Capped HIR Self-Acceleration, 120 `paal/{mir,qbe}` graphs)

Measured on freshly lifted per-round batches (median of 5 rounds after warmup under `DEFAULT_SELF_MAX_BYTECODE = 4096`;
exact identical op/MIR checksums `(7450, 7450, 7450, 7417, 8065, 83099)` across all modes):

| Stage | `base` ceval | `new` ceval | `base` hir-4k | `new` hir-4k | Speedup (`new` hir-4k vs `base` ceval) | Speedup (`new` hir-4k vs `base` hir-4k) |
|---|---:|---:|---:|---:|---:|---:|
| `FoldConstants` | 121.73 ms | 96.25 ms (1.26x) | 101.33 ms (min 98.70) | **76.15 ms** (min **63.34**) | **1.60x** (1.92x min) | **1.33x (-24.9%)** (1.56x min) |
| `AnalyzeIntRanges` | 14.04 ms | 5.63 ms (2.49x) | 14.10 ms (min 13.53) | **3.92 ms** (min **3.72**) | **3.58x** (3.77x min) | **3.60x (-72.2%)** |
| `EliminateGuards` | 21.13 ms | 21.90 ms | 17.38 ms (min 17.16) | 29.52 ms (min **17.41**) | 1.21x min | 0.99x min (noise on warm tier-up) |
| **`EscapeAnalysis` (PEA)** | 167.72 ms | **140.68 ms (1.19x)** | 149.61 ms (min 140.90) | **107.15 ms** (min **103.68**) | **1.57x** (1.62x min) | **1.40x (-28.4%)** |
| **`all_pass` (12-pass HIR)** | 702.02 ms | **607.25 ms (1.16x)** | 549.28 ms (min 533.15) | **454.55 ms** (min **438.71**) | **1.54x** (1.60x min) | **1.21x (-17.2%)** |
| `Lowerer` | 374.73 ms | 369.24 ms (1.01x) | 172.03 ms (min 164.66) | **163.85 ms** (min **161.04**) | **2.29x** | **1.05x (-4.8%)** |

In the combined 4 KB self-accel run, `new` promoted **947 optimizing functions (209 `[FL]` frameless)** vs **896
optimizing (187 `[FL]`)** on `base`, with `FoldConstants._step`, `AnalyzeIntRanges.run`, `Lowerer._op`, and
`PEA _Stepper._step_op` **all four** compiling to Tier-2 native code instead of being `DISABLED` for exceeding 4 KB.

### 4.4 Real Workloads (`x/hirbench.py real http_ping marshal json_stream sql_render --columns 'ceval,hir direct'`)

- Zero compile errors (`0 errors`, `refused {'unsupported_op': 1}`).
- All 4 workloads settled cleanly: `http_ping` **0.60x**, `marshal` **0.35x**, `json_stream` **0.51x**, `sql_render`
  **0.38x** vs `ceval`.

---

## 5. Verification

- `make fix && make check`: **0 issues** (`fixdocstrings`, `flake8`, `ruff`, `mypy` across 818 source files).
- `paal/hir/matching/tests/` (23 unit + AOT + `OpTraits` + DI + scratch-safety + `MUTATED_OP` barrier + HIR
  Optimization Garden tests) under `--hir-refs 8`: **23 passed** (including `[FL]` frameless & spliced Layer 2C,
  PEA `VirtualRecord`/`VirtualTuple` + spliced Layer 2B `Match`, and production `FoldConstants`, `AnalyzeIntRanges`,
  and `PEA` matchers — with `pea.IsNone`, `pea.LoadField`, and `pea.GuardType` all verifying `[FL]` frameless with 0
  hot-path deopts).
- `.venv/bin/python -m pytest -q --skip-backends -n 24 paal`: **2,305 passed, 2 skipped, 1 xfailed, 214 subtests passed**
  (0 failures).
- Refcount parity suite (`--hir-refs 8 -n 16` across `matching/tests/`, `garden/`, `test_escape.py`, `vault/tests/`,
  `test_clean.py`, `test_cross_arch.py`): **169 passed** (0 failures).
- Invariant, self-accel, arena & matching suite (`test_independence`, `test_lazy_imports`, `test_clean`,
  `test_self_accel`, `test_arena`, `paal/hir/matching/tests/`): **70 passed**.
- Hookless suite (`--hookless -n 8` across `matching/tests/`, `test_escape.py`, `test_clean.py`, `test_independence.py`,
  `test_self_accel.py`, `test_arena.py`): **99/99 passed** (only `test_lazy_imports.py::test_class_body_dict_or_globals_and_deref`
  expects C `__build_class__` class-body execution through the frame-eval hook, unavailable under `--hookless`).
- 24-module differential CPython stdlib soak (`.venv/bin/python -m paal.tools.soak --direct-entries --jobs 16`):
  **24 modules, 0 differing (2 known)** in 3.0 min.
- Boundary & hygiene checks: **0 edits** to `paal/utils/dataclasses/` or `paal/_rt/`; **0** prohibited terms; **0**
  dense >4-class `isinstance` tuples introduced.

---

## 6. Intentionally Deferred

- **Build-time AOT `.py`/`.pyc` generation step:** Intentionally not wired into the build system per design scope;
  `CompiledSource.render_aot_module()`, SHA-256 `fingerprint`, and `PrebuiltLoader` are tested end-to-end (including
  round-trip AOT compilation of `default_fold_matcher()`, `default_range_matcher()`, `default_core_lower_matcher()`, and
  `default_pea_step_matcher()`) so a future build-time / Vault AOT loader drops in without modifying any rules.
- **Additional imperative passes:** Remaining large stateful passes (`lifting/lifter.py`, `passes/hoisting.py` hoisting
  loop, `passes/refcounts.py` main loops) can be incrementally migrated onto `paal/hir/matching` and `fusions.py` as
  needed.

---

## 7. Next Steps (Handoff Roadmap)

### 7.1 Next-Generation Pure-Python Dataclasses & Container Codegen

Building directly on the 26 hand-written target layouts in `paal/tools/bench_dc_next.py` ([docs/112](112-virtual-containers-pea-inlining-and-nextgen-dataclasses.md)), once the core `paal/utils/dataclasses/` redesign settles:

1. **Specialized sentinel-default `__replace__` codegen:** Generate explicit keyword-argument `__replace__(self, *, a=_MISSING, b=_MISSING, ...)` methods instead of generic `**kwargs` / `dc.replace(...)` reflection. Already proven zero-alloc under PEA in `test_garden_pea_replace_sentinel_and_kwargs_zero_alloc`. Once live, revisit mutating-in-place sites such as `Blk.jmp` to see whether immutable `dc.replace` folds cleanly to zero allocations.
2. **Pure-Python `PackedByteArrayVec` & `DenseVector`:** `PackedByteArrayVec` (`bytearray` + `struct.Struct` + loop-hoisted `ArrayBuf('ba')`) already beat `no_gc` + C++ arena on synthetic QBE (`4.909 ms` vs `6.578 ms`, `-83.4%` GC objects, lowest GC pause). Expose this as a dataclass-generated container shape and pair it with a pure-Python `DenseVector` (fixed small-N inline fields on the dataclass via `@dc.field_extra_options(inline=True)` before spilling to secondary storage) to handle tiny per-block vectors (`Blk.ins`, mean ~4 items) without list/pointer chasing.
3. **Selective `FlatSoa` / adaptive SoA adoption:** Now that PEA is cleanly modularized and self-accelerating, re-evaluate `FlatSoa` strictly on **large, dense homogeneous arrays** (`N >> 4`, e.g. `Fn.tmp` or large IR/analysis tables) rather than tiny per-block arrays (`Blk.ins`), or behind an adaptive small-inline → SoA container. Long-term, evaluate whether pure-Python packed/inline containers can shrink or retire the C++ arena slab cage (`paal/_rt/arena.cc`) and `__del__` hooks.
4. **Zero-overhead marker superclasses (`Final` et al.):** Revisit why marker base classes (like a runtime-enforced `class Final`) currently interfere with `__slots__` / `no_gc` / struct layout invariants so common marker mixins work without giving up unboxed/frameless fast paths.
5. **Unified Build-Time AOT Codegen (Dataclasses + Matchers + `llpy`):** Wire optional build-time `.py`/`.pyc` emission for both `paal/utils/dataclasses/` and `paal/hir/matching/` (`CompiledSource.render_aot_module()` + SHA-256 `fingerprint` + `PrebuiltLoader`), keeping seamless runtime fallback so dev workflows never require a build step. Pair with a Vault-preloaded self-accel boot path so startup avoids cold self-compile cascades.

### 7.2 Remaining `paal/hir/matching/` & `OpTraits` Migrations

1. **High-value remaining imperative waterfalls (>4 KB / heavy `isinstance` chains):**
   - `paal/hir/passes/hoisting.py`: `_hoist_once` (especially the 25-branch hoist-key chain).
   - `paal/hir/passes/refcounts.py`: `_demote_and_elide_immortal` and `_mark_quiet_releases` (24-branch chain).
   - `paal/hir/passes/loads.py`: `_forward_mutable` (24-branch chain) and `_forward_nonescaping_write_once`.
   - `paal/hir/passes/escape/iters.py` (8 parallel `_try_virtualize_*_iter` scanners) and remaining scanners in `paal/hir/passes/escape/fusions.py` — strong fits for `paal/hir/matching/fusions.py`.
   - `paal/hir/lifting/lifter.py` (`_instr`, `_compare_op`, `_binary_op`), `paal/hir/lifting/calls.py` (`CallRules.builtin`, `CallRules.call`), and `paal/hir/ir/verifying.py` (`verify`).
2. **Selective HIR pass opt-in to live self-acceleration:** `_self_accel_prefixes()` (`paal/api.py`) currently covers `('qbe', 'asm', 'cpy', 'mir')` and excludes `hir` to avoid cold-start self-compile cascades. Now that `FoldConstants`, `AnalyzeIntRanges`, `Lowerer`, and `PEA` all sit under 4 KB and deliver 1.21x–3.60x speedups under 4 KB self-accel, benchmark selectively opting hot HIR pass modules (or pre-Vaulted HIR matchers) into live self-acceleration.
3. **DI composition:** All `RuleSet` / `CompiledMatcher` / `FusionRuleSet` APIs are constructor-injectable and injector-oblivious; when the broader codebase adopts `paal/utils/inject.py`, composing pass rules via multibindings (`array=True`) should drop in cleanly.

### 7.3 Compiler & Self-Accel Performance Follow-Ups

1. **Investigate remaining `pyperformance` laggards from [docs/112](112-virtual-containers-pea-inlining-and-nextgen-dataclasses.md):** Profile `deltablue` (`1.162x` vs Layer 6), `crypto_pyaes` (`1.069x`), and `richards` (`1.035x`) to find what regressed relative to Layer 6 or where PEA/inlining heuristics leave wins on the table.
2. **Revisit `astvm` (`hirbench real`):** Disabled by default (`DEFAULT_EXCLUDED_REAL_WORKLOADS`) because giant ~13 KB AST evaluator functions drove ~82.4% linear QBE `assemble` time (19 min total). Faster QBE register allocation / live-set work or compile-time budgeting for huge functions would bring it back into the default sweep.
3. **PEA extensions:** Virtual list slicing, comprehension / `dict.update` patterns, cross-loop virtual containers, and continuing to grow the HIR Optimization Garden (`paal/hir/tests/garden/`) whenever a new optimization lands.
4. **Surgical decomposition of remaining >4 KB backend functions:** Keep auditing `qbe`, `asm`, `mir`, and `hir` for any hot functions > `DEFAULT_SELF_MAX_BYTECODE = 4096` so nothing hot silently falls out of live self-acceleration.

---

## 8. Lessons Learned & Hard-Won Tidbits

Distilled from the full multi-track arc (self-accel layers 1–6, arena cage, TSan, CPython 3.15.3 upgrade, SoA post-mortem, PEA rewrite & Optimization Garden, virtual containers & next-gen dataclasses, and typed pattern matching):

### 8.1 HIR Self-Acceleration & JIT Ergonomics

- **The 4 KB cliff (`DEFAULT_SELF_MAX_BYTECODE = 4096`) is unforgiving and often invisible:** Any function over 4 KB bytecode is silently skipped (`DISABLED`) under live self-accel. Shrinking a monolithic dispatcher from 16–29 KB down to a `frozendict` dispatch + small per-op handlers does not just clean up the code — it flips the entire pass from interpreted to native Tier-2 (e.g. `FoldConstants`, `AnalyzeIntRanges`, `Lowerer`, and `PEA` all jumped 1.2x–3.6x).
- **Never `exec` hot generated code into a plain `dict`:** HIR skips `DepSet`-watched globals (`GuardGlobal`, 0 hot-path instructions) on functions whose `__globals__` isn't a real `sys.modules`-registered `ModuleType` (`CAVEATS.md`). Materializing generated matchers into a registered `ModuleType` unlocks `GuardGlobal`, inline handler splicing, and `[FL]` frameless entries.
- **Mind `fl_wait_states` on cold-only helper calls:** Even a rarely executed helper call on the first line of a handler (like `_note_post_capture_nofin` in `_step_guard_type` when `dtor_cap_owners` is empty 99.9% of the time) causes HIR to hold off `[FL]` frameless compilation waiting for the callee to promote. A cheap boolean/emptiness guard before calling cold helpers is both faster on the hot path AND unblocks `[FL]` frameless compilation.
- **Identity guards beat polymorphic `isinstance`:** `type(x) is Cls` and `type(x) in frozenset` hit fast `IsTypeVersion`/`GuardType` + unboxed `LoadMember` paths; `isinstance(x, <large tuple>)` is >16x slower even in `ceval` and kills specialization.
- **Avoid optimizing-heuristic overfitting:** Never tune inlining/cost constants solely for self-accel; structural wins (decomposing giant methods, fast-guarding cold helpers, `identity_unless_type=Dup` on `STRIP_DUP`) improve both `ceval` and general workloads (`hirbench real`, `pyperformance`).

### 8.2 Data Layout, SoA, and Pure-Python Performance

- **Measure container cardinality before paying layout indirection:** SoA (`FlatSoa`) lost on `Blk.ins` because basic blocks average ~4 instructions, so per-block SoA header + view allocation + bounds overhead dwarfed the locality gain. By contrast, `PackedByteArrayVec` (`bytearray` + `struct` + loop-hoisted `ArrayBuf('ba')`) crushed both regular lists and C++ `no_gc` arenas on synthetic QBE (`4.909 ms` vs `6.578 ms`, `-83.4%` GC objects) while staying 100% pure Python.
- **Pure-Python + HIR can match C extensions when loops stay unboxed:** Pure-Python int collections (`paal/utils/collections/ints/`) and `struct`/`array`/`bytearray` loops compile to tight native unboxed code with zero `__paal__` annotations — *provided* there is a permanent Garden/JIT test verifying zero `Generic`/`CallKnown` ops and `[FL]` frameless entries so regressions can't sneak in silently.
- **Zero-alloc `dc.replace` wants positional/keyword sentinel defaults, not `**kwargs`:** Passing a `**kwargs` dict forces dict allocation unless PEA sees the exact `BuildDict` + `DICT_MERGE` + consumer inline. Sentinel-default `__replace__` compiles to zero allocations effortlessly.

### 8.3 Partial Escape Analysis (PEA) & Refcount Subtlety

- **A clean CFG-wide PEA beats ad-hoc mode stacking every time:** Replacing the ~2,400-line monolithic `_try_virtualize_alloc_instance` with modular `pea/{model,analysis,stepping,steprules,finalize,commit}.py` turned adding mutable `BuildList`/`BuildEmptyDict` and `**kwargs` virtualization from "impossible whack-a-mole" into clean, localized rules.
- **Watch out for the "Big 5" PEA soundness traps (all caught by `--hir-refs 8` and 5-round `--full` soak):**
  1. *Multi-owned-alias materialization UAF:* Track exact `live_refs` per virtual object; never materialize refcnt=1 if an elided `Dup` alias and original are both still live.
  2. *Edge-materialized locals & `live_flag`:* Predecessor materializations must flush each predecessor's own bound locals cleanly without clobbering real locals on `half_virtual` merges.
  3. *Multi-entry loop header `SyntheticPhi`s:* Entry-merged phis that are loop-invariant MUST carry explicit self-edges from every back-edge predecessor so `commit.py` doesn't fill back-edges with `Const(None)`.
  4. *Bidirectional `coupled_vids`:* Abort propagation across coupled virtual objects/merges must flow in both directions, and superseded loop-iteration merge vids must be scrubbed on block reset.
  5. *Spliced-callee `state.drops` partitioning (`resuming.py`):* Values in `state.drops` that remain live into `outermost.resumed` (via edge-accurate SSA `Phi` liveness, including nested `VirtualList`/`VirtualDict` operands) belong to the caller on normal return and must only close on `raised` / `fo_leave` paths, never in `_finish_pushed`.
- **Break analyzer <-> stepper reference cycles explicitly:** With GC disabled (e.g. `test_lifetime.py`), a `_Analyzer <-> _Stepper` reference cycle keeps `TrackedBlock` and IR graphs alive indefinitely unless broken in a `finally:` block.

### 8.4 Free-Threaded CPython 3.15t, Clean Heap, TSan, and Tooling

- **`paal-scratch` heap isolation (`test_clean.py`) is sacred:** Anything allocated on a `paal-scratch` compile thread and pinned into a global cache (`sys.modules`, module-level dicts, `functools.lru_cache`) leaks across thread GC heaps on CPython 3.15t. Either pre-warm global caches on the clean main thread in `warm_compiler()` OR detect `is_scratch_thread()` and return ephemeral non-cached objects.
- **No `paal/_rt` or `llpy` assumption survives a CPython minor upgrade without checking C source:** Always treat even minor CPython bumps (`3.15.2 → 3.15.3`) as suspect and follow [UPGRADING.md](../../UPGRADING.md) end-to-end (bytecodes, `llpy/lib` C-source annotations, `_rt` internals, specialization sniffing, `rote`, `pyops`).
- **TSan finds real silent races that unit tests miss for months:** Running isolated TSan (`/tmp/paal-tsan-run`, leaving repo `_rt` non-TSan!) caught the 22-site double-`OB_MUTEX_OFF` bug, unsynchronized watcher registration, and missing ARM64 acquire loads (`ldarl`). Never trust "passes on x86_64" for lock-free reads.
- **5-round `--full` stdlib soak + `--hir-refs 8` is the ultimate soundness net:** The standard 3-round soak misses Tier-2 promotion on cold stdlib paths; the 5-round 111-module `--full` soak caught 4 subtle PEA corner cases that passed 2,300+ unit tests. And `--hir-refs 8` catches forced-leave refcount/resume bugs (like the `resuming.py` `_split_drops` double-close) immediately.
- **Beware editable-install `.pth` shadowing in detached worktree A/B benchmarks:** `/work/git/.venv`'s editable `.pth` injects `/work/git` into `sys.path` ahead of `PYTHONPATH`. Always strip `/work/git` from `sys.path` and `assert os.path.realpath(paal.__file__).startswith(worktree_root)` when running detached-worktree A/B comparisons!
- **Watch out for silent `continue` skips in rewrite loops:** In `FoldConstants._step`, returning `MUTATED_OP` and `continue`-ing early bypassed the `live_unboxes.clear()` barrier check at the bottom of the loop. Any loop with state-invalidation footers should either use a `finally`/shared post-step helper or clear barriers before `continue`.
- **Keep code human-readable:** Expand `isinstance` tuples of >4 classes to one class per line, insert blank lines between logical code paragraphs, avoid forbidden third-party compiler/VM names (clean-room discipline), and never touch `paal/utils/dataclasses/` or `paal/_rt/` outside tasks that explicitly scope them.
