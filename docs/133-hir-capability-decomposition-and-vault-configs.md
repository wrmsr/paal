# 133 - HIR Capability Decomposition and Vault Config Records

> **Status:** Implemented and verified across four commits on `master` (`52840b0`, `705623b`, `ff80a99`, `5851adf`
> over baseline `0db7133`). Four monolithic context/interface files totaling **5,760 lines** were deleted
> (`pea/context.py` 567 L, `lowering/context.py` 2,411 L, `lifting/lifter/context.py` 2,433 L, `lifting/rules.py`
> 349 L), leaving **zero non-IR-definition files >= 2,000 lines** across `paal/hir` (`3 -> 1`, with only `ir/ops.py`
> remaining). Giant constructor signatures collapsed across the entire HIR pipeline (`Lowerer` `24 -> 8`, `Lifter`
> `26 -> 6`, `lift(...)` `24 -> 4`, `PackStore` / `DiskCacheStore` `14 -> 2`, `VaultRouter` `14 -> 1`),
> `RelocatingLowerer` subclassing was replaced with `LowerHooks` composition, manual 17-field `LifterSnapshot`
> save/restore was replaced with `LiftScopeStack.enter_callee(...)` + `GraphEmitter.mark()/rollback()`, and
> GC-disabled refcount-only reclamation proofs in `test_lifetime.py` expanded from **47 to 136** tracked compiler
> collaborators with zero manual collaborator `dispose()` methods.

---

## 1. Goals & Scope Boundaries

Following [docs/120](120-architecture-debug-mode-dag-inversion-and-monolith-cleanup.md), which inverted `Lifter`,
`Lowerer`, and PEA from cyclic parent back-pointers into downward DAGs over `LiftContext`, `_LowerContext`, and
`PeaContext`, those shared context classes had grown into 2,400-line service locators where every collaborator
received access to everything and orchestrator constructors took 14--26 keyword arguments.

This cleanup restructured `paal/hir` into a shape natively amenable to Guice-style dependency injection -- **without
wiring `paal.utils.inject` yet** -- while respecting explicit boundaries:

1. **Small, typed `Abstract` capability interfaces (Option A):** Decompose each god-context into narrow,
   single-responsibility capabilities with explicit `Abstract` interfaces and downward-only concrete defaults.
2. **Grouped frozen input/config records & full caller migration:** Replace giant kwarg bags (`Lowerer`, `Lifter`,
   `lift`, `PackStore`, `DiskCacheStore`, `VaultRouter`) with cohesive frozen dataclass records and migrate **every**
   caller across `paal/` and `x/` (deleting legacy shims such as `LiftInputs`).
3. **Composition over inheritance:** Replace `RelocatingLowerer(Lowerer)` subclassing in Vault with an explicit
   `LowerHooks` strategy (`RelocationLowerHooks`).
4. **Strict non-goals:** No `paal.utils.inject` wiring in this session; no changes to global rule registries
   (`RULES`, `_KINDS`) or `paal/hir/matching/` AOT matcher codegen.

---

## 2. Commit-by-Commit Summary (`52840b0`..`5851adf` over `0db7133`)

| Track | Commit | Scope | Key Changes |
|---|---|---|---|
| **Track C** | `52840b0` | Pass contexts (`hoisting`, `pea`) | Extracted `LoopAnalysisState` + immutable `LoopView` (`hoisting/loopstate.py`); decomposed `PeaContext` (567 L, deleted) into `PeaCfgIndex` (`cfgindex.py`), `VirtualObjectTable` (`vtable.py`), `PeaEscapeTracker` (`tracker.py`), and `PeaEffectLog` (`effectlog.py`), injecting narrow collaborators into `_Stepper`, `_StateMerger`, and `_LoopAnalyzer`; expanded PEA GC-disabled weakref test (`3 -> 8`). |
| **Track A** | `705623b` | Lowering (`LowerContext`, `Lowerer`, `Emitter`) | Deleted `lowering/context.py` (2,411 L); introduced four frozen input records (`LowerTarget`, `LowerOptions`, `LowerVariant`, `LowerFeedback` in `lowering/inputs.py`), `LowerHooks` / `NO_LOWER_HOOKS` (`lowerrecords.py`), and 10 focused Layer 1--5 capability modules (`mirstate`, `assets`, `frameaddr`, `depstracker`, `arraylocks`, `materializer`, `framesync`, `excpads`, `guardsink`, `callouts`); shrank `mirlowering.py` (`1,713 -> 1,041 L`); replaced `RelocatingLowerer` inheritance with `RelocationLowerHooks(LowerHooks)` composition in `vault/reloc.py`; migrated all 13 `Lowerer(...)` callers; expanded lowering GC-disabled weakref test (`9 -> 73`). |
| **Track B** | `ff80a99` | Lifting (`LiftContext`, `Lifter`, `Lifting`, `LifterSnapshot`) | Deleted `lifting/lifter/context.py` (2,433 L) and `lifting/rules.py` (349 L, 44 abstract methods); created `paal/hir/lifting/capabilities/` (strictly at the bottom of the package DAG with an empty `__init__.py` to guarantee zero module-import cycles) holding four frozen input records (`LiftTarget`, `LiftFeedback`, `LiftEnvironment`, `LiftCallbacks`), Layer-0 records (`CfgState`, `InliningConfig`, `SpliceBudget`, `InliningState`), and seven narrow `Abstract` capabilities (`GraphEmitter`/`GraphMark`, `LiftScopeStack` with `enter_callee(...)` context manager, `CompilePolicy`, `FrameStateModel`, `ValueCoercer`, `FrameEffects`, `LandingBranchPolicy`); extracted `LocalsLifter` (`lifter/locals.py`, 496 L); deleted 17-field `LifterSnapshot` and `install_callee_env`; narrowed all 22 lifting/inlining collaborators; migrated all external callers (`compiling.py`, `test_lifetime.py`, `test_refcounts.py`, `x/selfcompile.py`, `x/codecache/bench/bench_hir_selfcompile.py`, `x/hirforms.py`); expanded lifting GC-disabled weakref test (`35 -> 55`). |
| **Vault** | `5851adf` | Vault store & router configs | Split 14-kwarg `PackStore` / `DiskCacheStore` and `VaultRouter` constructors (plus three duplicated 12-kwarg forwarding calls inside `VaultRouter`) into five frozen dataclass records (`PackStoreIdentity`, `PackBatchConfig`, `PackCompactionConfig`, `PackStoreConfig`, `VaultRouterConfig`) with `CacheConfig.to_router_config()`; migrated `engine.py`, `routing.py`, `test_unit.py`, and `test_lsm_vault.py`. |

---

## 3. Architectural Shape After Decomposition

### 3.1 Pass Contexts (Track C)

- **Hoisting (`paal/hir/passes/hoisting/`):** Mutable per-loop analysis maps moved out of `HoistLoopCtx` into
  `LoopAnalysisState` (`loopstate.py`), with frozen `LoopView` slices handed to read-only helpers.
- **PEA (`paal/hir/passes/escape/pea/`):** `_Analyzer` wires four focused Layer-1 collaborators (`PeaCfgIndex`,
  `VirtualObjectTable`, `PeaEscapeTracker`, `PeaEffectLog`) strictly downward into `_Stepper`, `_StateMerger`, and
  `_LoopAnalyzer`.

### 3.2 Lowering Capability DAG (Track A)

Strictly acyclic Layers 0--7 wired by `Lowerer` (`mirlowering.py`):

- **Layer 0 (Inputs & Records):** `LowerTarget`, `LowerOptions`, `LowerVariant`, `LowerFeedback`, `LowerHooks`,
  `LowerConfig`, `LowerContext` deleted.
- **Layer 1 (Leaf Capabilities):** `MirState` (`mirstate.py`), `CompileAssets` (`assets.py`), `FrameAddressing`
  (`frameaddr.py`), `DepTracker` (`depstracker.py`).
- **Layer 2:** `ArrayLockManager` (`arraylocks.py`), `ValueMaterializer` (`materializer.py`).
- **Layer 3:** `FrameSync` (`framesync.py`), `ExceptionPads` (`excpads.py`), `GuardSink` (`guardsink.py`).
- **Layer 4:** `ResumeLowering` (`resuming.py`), `DeoptEmitter` (`deoptemit.py`), `FramelessBuilder` (`frameless.py`).
- **Layer 5:** `CallOutLowering` (`callouts.py`), `DispatchLowering` (`dispatch.py`).
- **Layer 6 (Rule Families):** `ArithLowerer`, `AttributeLowerer`, `FieldLowerer`, `ReleaseLowerer`, `LoopLowerer`,
  `GenericLowerer`, `LeafLowerer`, `EndLowerer`, `TypeCheckLowerer`, `CallLowerer`, `CallCLowerer`, `BuiltinLowerer`
  (and its 10 narrow builtin sub-lowerers).
- **Layer 7 (Orchestrator):** `Lowerer` (`1,041 L`), accepting `hooks: LowerHooks = NO_LOWER_HOOKS` so Vault
  relocation (`RelocationLowerHooks`) composes cleanly instead of subclassing `Lowerer`.

### 3.3 Lifting Capability DAG & Package Layering (Track B)

Moving the Layer 0--4 lifting capabilities into `paal/hir/lifting/capabilities/` (with an empty `__init__.py`)
eliminates package-level import cycles between `lifter`, `inlining`, rule families, and `profiling/recording`
(where `Recorder` imports capability interfaces under `if ta.TYPE_CHECKING:`):

- **Layer 0 (`capabilities/{inputs,cfgstate,inliningstate,constants}.py`):** `LiftTarget`, `LiftFeedback`,
  `LiftEnvironment`, `LiftCallbacks`, `CfgState`, `InliningConfig`, `SpliceBudget`, `InliningState`.
- **Layer 1 (`capabilities/{graphemit,scopes}.py`):** `GraphEmitter` (`StandardGraphEmitter`, 13 abstract members,
  `mark()` / `rollback(GraphMark)`), `LiftScopeStack` (`StandardLiftScopeStack`, `enter_callee(...)` context manager
  replacing `LifterSnapshot` and `install_callee_env`).
- **Layer 2 (`capabilities/{policy,framemodel}.py`, `lifter/arrays.py`):** `CompilePolicy`, `FrameStateModel`,
  `ArrayTypeInferrer`.
- **Layer 3 (`capabilities/{coercer,effects}.py`, `profiling/recording.py`, `leaves.py`):** `ValueCoercer`
  (5 abstract members), `FrameEffects` (11 abstract members), `Recorder`, `LeafRules`.
- **Layer 4 (`capabilities/branchpolicy.py`, `lifter/{locals,joins}.py`):** `LandingBranchPolicy`
  (6 abstract members), `LocalsLifter`, `JoinAndLoopLifter`.
- **Layer 5 (`inlining/core.py`):** `Splicer`.
- **Layer 6:** `AttributeRules` (+ `SpecialAttrRules`, `AttributeStoreRules`), `BuiltinRules`, `CallRules`
  (+ `BuiltinOpEmitters`, `BuiltinContainerEmitters`, `StructCallRules`), `ArithLifter`, `ContainerAndOpLifter`.
- **Layer 7 (`inlining/core.py`):** `Inliner`.
- **Layer 8 (`lifter/control.py`):** `ControlLifter`.
- **Layer 9 (`lifter/core.py`):** `Lifter` (passes `self.lift_instr` at call time only; never stored on any
  collaborator).

### 3.4 Vault Config Records (`paal/hir/vault/{store,routing,engine}.py`)

- `PackStoreIdentity(arch, epoch, epoch_mode, pkg_root_dir)`
- `PackBatchConfig(flush_entries, flush_bytes, fsync)`
- `PackCompactionConfig(compact_threshold, auto_compact, max_bytes, max_variants)`
- `PackStoreConfig(identity, batch, compaction, read_only, compress)` -> `PackStore(pack_dir, config)` /
  `DiskCacheStore(root, config)`
- `VaultRouterConfig(cache_dir, fallback_dir, store)` -> `VaultRouter(config)` (resolving `arch`/`epoch` once into
  `self._store_config` and eliminating three duplicated 12-kwarg store constructors)

---

## 4. Before / After Metrics (`0db7133` -> `5851adf`)

### 4.1 Constructor & API Surface Reduction

| Symbol | Baseline (`0db7133`) | HEAD (`5851adf`) | Delta |
|---|---:|---:|---:|
| `Lowerer.__init__` params | 24 | **8** (4 records + 4 optional DI hooks/matchers) | **-67%** |
| `Lifter.__init__` params | 26 | **6** (4 records + 2 optional matchers) | **-77%** |
| `lift(...)` params | 24 | **4** (4 grouped frozen records) | **-83%** |
| `PackStore.__init__` params | 14 | **2** (`pack_dir`, `config`) | **-86%** |
| `DiskCacheStore.__init__` params | 14 | **2** (`root`, `config`) | **-86%** |
| `VaultRouter.__init__` params | 14 | **1** (`config`) | **-93%** |
| `Lifting` abstract base | 1 interface, 44 methods | **deleted** (7 focused interfaces, 5--24 members each) | decomposed |
| `LifterSnapshot` manual state fields | 17 fields saved/restored manually | **deleted** (`LiftScopeStack.enter_callee` + `GraphMark`) | eliminated |

### 4.2 Hand-Written File Census (`paal/hir/`, excluding `tests/`, `_dataclasses.py`, `_matchers_*.py`)

| Metric | Baseline (`0db7133`) | HEAD (`5851adf`) | Delta |
|---|---:|---:|---:|
| Hand-written Python files | 224 | 249 | +25 |
| Files >= 3,000 lines | 1 (`ir/ops.py`) | 1 (`ir/ops.py`) | 0 |
| Files >= 2,000 lines | 3 | **1** (`ir/ops.py` only) | **-2 (-67%)** |
| Files >= 1,500 lines | 7 | 6 | -1 |
| Largest non-IR-def file | `lifting/lifter/context.py` (2,433 L) | `lifting/builtins.py` (1,664 L) | **-769 L (-31.6%)** |
| `lowering/mirlowering.py` | 1,713 L | **1,041 L** | **-672 L (-39.2%)** |
| Deleted god-context / god-interface LOC | 5,760 L (4 files) | **0 L** | **-5,760 L** |

### 4.3 Refcount-Only Acyclic Lifetime Proofs (`paal/hir/tests/test_lifetime.py`, GC disabled)

| Test | Baseline (`0db7133`) | HEAD (`5851adf`) |
|---|---:|---:|
| `test_lowerer_and_collaborators_acyclic_with_gc_disabled` | 9 weakrefs | **73 weakrefs** |
| `test_lifter_and_collaborators_acyclic_with_gc_disabled` | 35 weakrefs | **55 weakrefs** |
| `test_pea_analyzer_and_stepper_acyclic_with_gc_disabled` | 3 weakrefs | **8 weakrefs** |
| **Total tracked compiler collaborators (0 `dispose()` hacks)** | **47** | **136** |

---

## 5. Verification Matrix (`5851adf`, `<= 16` vcores)

All verification commands ran on `.venv` (CPython `3.15.3t` free-threading build, non-PGO/LTO, GCC 13.3.0) capped at
`<= 16` vcores:

| Check | Command | Result |
|---|---|---|
| Codegen idempotency (2 passes) | `dataclasses.cli gen`, `hir.matching.cli gen`, `manifests.cli gen`, `tools.gitgenerated` | **PASS** -- 100% `[unchanged]` on pass 2 (46 generated files) |
| Docstrings, lint, typing | `fixdocstrings -j 16`, `ruff check paal`, `flake8 -j 4 paal`, `./python -m mypy paal` | **PASS** -- 0 issues across **1,281** source files |
| Full `--skip-backends` suite | `./python -m pytest -q -n 16 --skip-backends paal` | **2,931 passed, 6 skipped, 1 xfailed, 214 subtests passed** (1 timeout under 16-worker contention in `test_combined_stress.py::test_nogc_soa_reclaim_and_paal_gc_interleaved`; passed standalone in 8.4s and in the combined stress run) |
| Combined stress & invariants | `./python -m pytest -q -n 16 paal/tests/test_combined_stress.py paal/hir/tests/test_{lifetime,independence,lazy_imports}.py paal/tests/test_{import,clean,pin}.py` | **PASS** -- **68 passed, 2 skipped, 0 failed** (zero scratch leaks, zero `hir`<->`rote` cross-imports, lazy `install()`, 136 GC-disabled weakrefs) |
| Hookless suite | `./python -m pytest -q -n 16 --hookless paal/tests` | **PASS** -- **670 passed, 28 skipped, 0 failed** |
| Full `--hir-refs 8` suite | `./python -m pytest -q -n 16 --hir-refs 8 paal/hir/tests paal/llpy/tests paal/hir/vault/tests` | **920 passed, 1 skipped** (1 pre-existing same-worker isolation issue in `test_store_subscr_and_waiting.py::test_store_list_int_finalizer_and_frame_inspection` when sharing an xdist worker after test 1 leaves `reprofile_sites` on module-global `_put_in_list`; passes standalone in 7.0s) |
| Dual-arch offline selfcompile | `./python x/selfcompile.py --arch both --jobs 16` | **PASS** -- **19,035 / 19,042 compiled (100.0%), 7 refused, 0 errors** across `amd64` + `arm64` (450.56s wall) |
| Stdlib soak (24 mod, hooked) | `./python -m paal.tools.soak --engine hir --jobs 16` | **23/24 identical** (`2 known`) + `test.test_dataclasses` recheck **0 differing** (662 compiles, 168 opt) -- sole batch diff was the pre-existing `test_no_types_no_typing_import` background compile race noted in `docs/126` |
| Stdlib soak (24 mod, hookless) | `./python -m paal.tools.soak --engine hir --hookless --jobs 16` | **PASS** -- **24/24 modules, 0 differing** (`1 known`, 2.8 min) |
| 4-app real sanity check (non-PGO/LTO `3.15.3t`) | `./python x/hirbench.py real http_ping marshal json_stream sql_render` | **PASS** -- all 3 modes (`hir`, `hir direct`, `hir no hook`) settled cleanly (`http_ping` 0.48x, `marshal` 0.54x, `json_stream` 0.44x, `sql_render` 0.34x `hir direct/ceval`; note non-PGO/LTO interpreter flatters JIT ratios vs release builds) |
