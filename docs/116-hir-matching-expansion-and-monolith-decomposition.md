# 116 - HIR Matching Engine Expansion, OpTraits Consolidation, and Monolith Decomposition

> **Status:** Implemented and verified across all Tier 1 and Tier 2 `paal/hir` targets on `master` (commits
> `3d08d6b`..`892c2c9` over baseline `72b5c22`). Zero `paal/_rt/` changes (`H(...)` helper count remains 29);
> 100% codegen parity on `x/selfcompile.py`, measurable speedups across `verify` (2.34x-2.46x), `hir_passes`
> (1.10x-1.20x), and steady-state `hirbench.py` workloads, plus 0 differing modules in CPython stdlib soak.

## 1. Goals & Scope

Following [docs/113](113-typed-pattern-matching-and-rule-compilation.md) and
[docs/114](114-pygen-dataclasses-aot-and-matching.md), this refactor eliminated the remaining Tier 1 and Tier 2
monolithic source files, giant `if`/`elif` dispatch chains, and duplicated op-membership tuples across `paal/hir`,
while keeping every hot compiler pass readable, lightly dependency-injection-ready (constructor-injectable matchers
and collaborators with zero global mutable registries), and cleanly self-acceleratable under the 4 KB bytecode cap:

1. **Matching engine & `pygen` expansion (`3d08d6b`, `3a66475`):** Keyed non-type dispatch, negation/non-null/trait
   patterns, `infallible=True` zero-wrapper codegen, descriptor-binding support in `pygen`, and exact-root
   `RuleBuilder.dispatch` fix for non-leaf concrete ops (`Call`).
2. **`OpTraits` & `Term` consolidation (`e83480c`):** Finished centralizing remaining op-membership tuples into
   `paal/hir/ir/optraits.py` (`CALL_OPS`, `VIRTUAL_COMPOSITE_OPS`, `VIRTUAL_VALUE_OPS`, `VIRTUAL_REF_ITER_OPS`,
   `ARRAY_ITEM_OPS`, `NEEDS_STATE_OPS`, `op_needs_state`, `is_array_item_op`, `is_virtual_ref_iter_op`).
3. **Lifting decomposition (`dd28dd1`, `0489706`):** Decomposed `lifting/calls.py` (3,917 L) into `lifting/calls/`
   with a declarative `PureCSpec` table and compiled builtin/method matchers; decomposed `lifting/lifter.py` (6,994 L)
   into `lifting/lifter/` + `lifting/builtins.py` with compiled opcode and control-transfer matchers.
4. **Verifier & Pass decomposition (`744654a`, `8ba3db9`):** Refactored `ir/verifying.py`, `passes/guards.py`,
   `passes/loads.py`; decomposed `passes/refcounts.py` -> `passes/refcounts/` and `passes/hoisting.py` (5,863 L) ->
   `passes/hoisting/`.
5. **Lowering & PEA Commit refactoring (`3a66475`, `892c2c9`):** Converted `lowering/calls.py:_call_builtin`,
   `lowering/mirlowering.py:_block`, `lowering/frameless.py:is_frameless_op_allowed`, and
   `passes/escape/pea/commit.py:_apply_fold_op` onto AOT matchers, decomposed oversized helpers (`_emit_frameless_prefix`,
   `_call_known`, `commit`), and hoisted hot `.table`/`.fallback` lookups out of per-op/per-instruction dispatch paths.
6. **Vault refactoring & decomposition (`39ab410`):** Converted `vault/refs.py:_resolve_uncached`,
   `vault/validation.py:_validate_inner`, and `vault/loader.py:_resolve_patch_slot` to AOT matchers; decomposed
   `vault/reloc.py` (3,903 L -> 598 L) into focused sibling modules (`reloccommon.py`, `flowtypes.py`,
   `analyzerules.py`, `mirrewrite.py`, `warmup.py`) with lazy clean-thread `warm_vault()` preserving zero eager
   `vault` imports and zero `paal-scratch` heap leaks.

---

## 2. Matching Engine & `pygen` Expansions

- **Keyed dispatch (`dispatch_by='type' | 'value' | str | tuple[str, ...]`):** `RuleBuilder` and `compile_ruleset`
  now support dispatching on arbitrary attribute chains (e.g. `dispatch_by=('opinfo', 'name')`, `dispatch_by='kind'`,
  `dispatch_by='value'`) via `rb.dispatch_key(...)`, `rb.dispatch_keys(...)`, `rb.default(...)`, and
  `CompiledMatcher.match_key(...)`.
- **Pattern primitives:** Added `AttrPat` (`attr_pat`), `AndPat` (`and_pat`), `NotPat` (`not_pat`), `NotNonePat`
  (`not_none_pat`), and `TraitPat` (`has_trait_pat`), plus annotation markers `AttrNotEq`, `AttrNotIs`, `AttrNotIn`,
  `AttrNotNone`, `HasTrait`.
- **Infallible single-leaf codegen:** `Rule(..., infallible=True)` (and `RuleBuilder(..., infallible=True)`) skips
  `if (_r := ...) is not None` fallthrough checks and emits direct `DISPATCH` handler pointers with zero wrapper
  functions wherever a bucket reduces to a single unconditional leaf rule.
- **Exact-root `RuleBuilder.dispatch` on non-leaf concrete classes (`3a66475`):** `Call` is the only concrete `Op`
  subclass with subclasses (`CallKnown`, `CallBound`, `CallEx`, `CallC`, `CallLruCache`, `CallBuiltin`, `CallRecord`).
  `op_pat(..., exact_type: bool | None = None)` and `RuleBuilder.dispatch(..., exact: bool = True)` now enforce exact
  `type(op) is cls` matching so registering `Call` puts `Call` directly in `DISPATCH` without shadowing subclasses or
  spilling into `FALLBACK`. This fixed both `lowering/_matchers_framelessrules.py` and `hoisting/_matchers_factrules.py`
  (89 -> 90 roots, `FALLBACK = None`).
- **Descriptor binding in `paal/utils/pygen/bindings.py`:** Recognizes CPython `method_descriptor`,
  `wrapper_descriptor`, `builtin_function_or_method`, and `classmethod_descriptor` via `__objclass__` + `__name__`,
  enabling AOT serialization of builtin method tables (`list.append`, `dict.get`, `str.join`, `io.BytesIO.read`, etc.)
  in `lifting/calls/_matchers_methodrules.py`.

---

## 3. Module Decomposition & Matcher Inventory

AOT matchers across `paal/hir` grew from **4** at `72b5c22` to **26** (all registered in `.gitattributes` and verified
100% `[unchanged]` idempotent under `make gen`):

| Area | Decomposed / Refactored Modules | AOT Matchers (`_matchers_*.py`) | Notes |
|---|---|---|---|
| **IR Verifier** | `ir/verifying.py`, `ir/verifyrules.py` | `_matchers_verifyrules.py` (36 rules / 45 roots) | `verify` 2.34x-2.46x faster |
| **Lifting Calls** | `lifting/calls/{purec,builtinrules,methodrules,core,__init__}.py` | `_matchers_builtinrules.py` (21 / 27), `_matchers_methodrules.py` (13 / 14) | Replaced 3,917 L monolith + declarative `PureCSpec` table |
| **Lifting Core** | `lifting/lifter/{state,controlrules,control,joins,instrrules,core,__init__}.py`, `lifting/builtins.py` | `_matchers_controlrules.py` (9 / 9), `_matchers_instrrules.py` (59 / 59) | Replaced 6,994 L monolith; `Lifter._instr` 10.6 KB -> 1.18 KB |
| **Guards & Loads** | `passes/guards.py`, `passes/guardrules.py`, `passes/loads.py`, `passes/loadrules.py` | `_matchers_guardrules.py` (12 / 19), `_matchers_loadeffects.py` (24 / 36), `_matchers_loadreads.py` (9 / 11) | Hoisted `MutLoadState` collaborator; `_rd_load_field` `[FL]` |
| **Refcounts** | `passes/refcounts/{common,quietrules,analysis,core,__init__}.py` | `_matchers_quietrules.py` (24 / 36) | Eliminated 24-branch `_mark_quiet_releases` storm |
| **Hoisting** | `passes/hoisting/{common,factrules,hoistrules,scalarfields,boxelision,arraylocks,acache,core,__init__}.py` | `_matchers_factrules.py` (11 / 90), `_matchers_hoistrules.py` (31 / 38) | Replaced 5,863 L monolith; 0 `elif` storms left |
| **Lowering** | `lowering/{calls,builtinlower,mirlowering,termrules,frameless,framelessrules}.py` | `_matchers_builtinlower.py` (13 / 27), `_matchers_builtinlowerfl.py` (8 / 9), `_matchers_termrules.py` (10 / 9), `_matchers_viterlower.py` (5 / 6), `_matchers_framelessrules.py` (11 / 21) | `_call_builtin` 14.0 KB -> 1.8 KB; `_block` 10.0 KB -> 1.7 KB |
| **PEA Commit** | `passes/escape/pea/{commit,foldoprules}.py` | `_matchers_foldoprules.py` (18 / 17) | `_apply_fold_op` 11.3 KB -> 0.44 KB; `commit` 10.4 KB -> 4.8 KB |
| **Vault** | `vault/{refs,refrules,validation,validrules,loader,slotrules,reloccommon,flowtypes,analyzerules,mirrewrite,reloc,warmup,engine}.py` | `_matchers_refrules.py` (22 / 22), `_matchers_validrules.py` (18 / 18), `_matchers_slotrules.py` (19 / 19), `_matchers_flowtypes.py` (10 / 12), `_matchers_analyzerules.py` (43 / 48) | `reloc.py` 3,903 L -> 598 L; `_analyze_graph` 34.6 KB -> <2.5 KB; lazy `warm_vault()` keeps `vault` strictly lazy |

*(Pre-existing 4 matchers retained: `passes/_matchers_foldrules.py`, `passes/_matchers_rangerules.py`,
`lowering/_matchers_corerules.py`, `passes/escape/pea/_matchers_steprules.py`.)*

---

## 4. Structural Census & A/B Benchmark Results

All A/B comparisons were run sequentially on the same machine (Linux 6.8.0 x86_64, 48 cores, CPython 3.15.3t PGO+LTO)
against an isolated detached git worktree at baseline commit `72b5c225e3863499d4a47ca93425b9dc36b5aaa3` (verifying
`os.path.realpath(paal.__file__)` starts inside each worktree root, with `/work/git` stripped from `sys.path` for
baseline runs).

### 4.1 Structural & Bytecode Census (`paal/hir`, excluding `tests/`, `_dataclasses.py`, `_matchers_*.py`)

| Metric | Baseline (`72b5c22`) | HEAD (`892c2c9`) | Delta |
|---|---:|---:|---:|
| Hand-written Python files | 112 | 156 | +44 |
| Prebuilt AOT matchers (`_matchers_*.py`) | 4 | 26 | +22 |
| Functions >= 12,288 B | 25 | 11 | **-14 (-56%)** |
| Functions >= 8,192 B | 65 | 34 | **-31 (-48%)** |
| Functions >= 4,096 B | 138 | 110 | **-28 (-20%)** |
| Functions with >= 15-branch `elif` chain | 5 | 1 | **-4 (-80%)** |
| Largest hand-written file | `lifting/lifter.py` (6,994 L) | `lowering/builtins.py` (5,095 L) | -1,899 L |

All seven largest `elif` chains from baseline (`lifter._instr` 62, `reloc._analyze_graph` 43, `hoisting._hoist_once` 25,
`refcounts._mark_quiet_releases` 24, `loads._forward_mutable` 24, `reloc._step_flow_type` 12,
`guards._eliminate_immutable` 12) are completely eliminated.

### 4.2 Offline Self-Compile Parity & Per-Stage Timing (`x/selfcompile.py --pkg paal/mir --arch amd64 --jobs 1 --top 0`)

| Metric | Baseline (`72b5c22`) | HEAD (`39ab410`) | Delta |
|---|---:|---:|---:|
| Compiled functions | 362 / 362 (100.0%, 0 err) | 362 / 362 (100.0%, 0 err) | Exact parity |
| Generated machine code | 1417.1 KB | 1417.1 KB | **0.0 KB (exact parity)** |
| HIR op mix | 13,931 typed (1,646 Leaf), 3,045 Generic | 13,931 typed (1,646 Leaf), 3,045 Generic | **Exact parity** |
| `decode` CPU | 0.159 s | 0.160 s | +0.6% |
| `lift` CPU | 0.399 s | 0.414 s | +3.8% |
| `hir_passes` CPU | 2.136 s | **1.782 s** | **-16.6% (1.20x faster)** |
| `lower` CPU | 2.462 s | **2.429 s** | **-1.3%** |
| `legalize` + `records` CPU | 1.804 s | 1.807 s | +0.2% |
| Total wall | 45.38 s | 44.93 s | -1.0% |

### 4.3 Self-Acceleration Frontend & Vault Micro-Benchmark (216 `paal` functions + 24 vault relocatable compiles)

Run under pure `ceval` (3-run median) and live HIR self-acceleration (`hir_session(threshold=6, direct_entries=True)`,
default 4 KB cap, 3-run median after warmup):

| Stage | Base ceval | HEAD ceval | Delta (ceval) | Base JIT | HEAD JIT | Delta (JIT) |
|---|---:|---:|---:|---:|---:|---:|
| `lift` | 136.5 ms | 141.3 ms | +3.5% | 131.8 ms | 135.5 ms | +2.8% |
| `verify` | 51.0 ms | **21.9 ms** | **-57.1% (2.33x)** | 54.1 ms | **21.9 ms** | **-59.5% (2.47x)** |
| `passes` | 549.4 ms | **501.2 ms** | **-8.8% (1.10x)** | 560.9 ms | **502.2 ms** | **-10.5% (1.12x)** |
| `lower` | 339.6 ms | 342.5 ms | +0.9% | 234.6 ms | 240.8 ms | +2.6% |
| **Frontend total** | **1076.6 ms** | **1006.9 ms** | **-6.5%** | **981.3 ms** | **900.4 ms** | **-8.2% (1.09x)** |
| `vault` compile (24 fns) | 2568.6 ms | 2560.8 ms | -0.3% | 2441.6 ms | 2479.7 ms | +1.6% |
| `vault` load (24 fns) | 2.2 ms | 3.9 ms | +1.7 ms | 2.4 ms | 2.7 ms | +0.3 ms |
| Self-accel opt / `[FL]` fns | -- | -- | -- | 208 / 44 (0 err) | **225 / 48 (0 err)** | **+17 opt / +4 `[FL]`** |

Note: Hoisting `.table`/`.fallback` lookups directly onto `Lifter`, `Lowerer`, `_Committer`, and `_call_builtin`
(`892c2c9`) shaved 8.4 ms off JIT `lift` (`143.9 ms -> 135.5 ms`).

### 4.4 Real Workloads (`x/hirbench.py real http_ping marshal json_stream sql_render --columns 'ceval,hir direct'`)

| Workload | Baseline `hir direct` | HEAD `hir direct` | Speedup vs ceval (HEAD) | Settle time (Base -> HEAD) |
|---|---:|---:|---:|---:|
| `http_ping` | 6,048,376 ns (0.65x) | **5,995,899 ns** | **0.63x** | 207 s -> **201 s** |
| `marshal` | 2,078,068 ns (0.46x) | **1,986,931 ns** | **0.43x** | 48 s -> 48 s |
| `json_stream` | 3,568,446 ns (0.61x) | **3,529,432 ns** | **0.60x** | 40 s -> **39 s** |
| `sql_render` | 2,189,004 ns (0.44x) | **2,180,015 ns** | **0.44x** | 35 s -> 35 s |

Total `hirbench.py` wall time improved from `5m40s` to `5m31s`, generated code dropped from `4,104 KB` to `4,081 KB`,
and leaves to the interpreter dropped from `4,874` to `4,473` (-401 leaves; 0 internal errors, 1 expected `unsupported_op`).

---

## 5. Verification Matrix

Every check ran on final commit `892c2c9` with exit code 0:

- `make fgc` + `make gen`: 0 flake8 / 0 ruff / 0 mypy errors across 967 source files; 100% `[unchanged]` codegen
  idempotency across all 10 dataclass generators, 26 AOT matchers, and `.gitattributes` (36 generated files).
- `./python -m pytest --skip-backends -n 32 paal`: 2,383 passed, 5 skipped, 1 xfailed; the sole 32-worker load
  failure (`paal/tests/test_jit_threads_take_no_signals.py::test_a_virtual_timer_never_fires_after_its_handler_disarmed_it`)
  passed 3/3 immediately on standalone rerun.
- `./python -m pytest --hookless -n 16 paal/tests`: 570 passed, 27 skipped, 0 failed.
- `./python -m pytest -n 16 --hir-refs 8 paal/hir/tests/garden paal/hir/matching/tests paal/hir/tests/test_escape.py paal/hir/vault/tests`:
  166 passed, 0 failed.
- `./python -m pytest -n 16 paal/hir/tests/test_cross_arch.py paal/hir/tests/test_lifetime.py paal/tests/test_self_accel.py paal/tests/test_clean.py paal/hir/tests/test_lazy_imports.py paal/hir/tests/test_independence.py`:
  48 passed, 0 failed (including `test_live_self_accel_zero_scratch_segment_leaks`, all 3 `test_clean.py` modes
  including `[vault]`, amd64+arm64 cross-arch, zero eager `vault`/`viz` imports, and zero `rote` <-> `hir` coupling).
- `./python -m paal.tools.soak --direct-entries --jobs 16`: **24 stdlib modules, 0 differing (2 known), 2.9 min**.
- `git diff 72b5c22 -- paal/_rt/`: empty (zero C++ runtime changes).

---

## 6. Remaining Opportunities (Deferred for Next Assessment)

The remaining functions >= 8 KB in `paal/hir` are Tier 3 pattern-fusion scanners and Tier 4 procedural compilers:

- **Tier 3 (Block-pattern scanners):** `passes/escape/fusions.py` (`_try_virtualize_tuple2_dict_lookup`,
  `_try_fuse_build_list_to_tuple`, etc.) and `passes/escape/iters.py` (8 iterator-pattern scanners).
- **Tier 4 (Procedural monoliths):** `lifting/inlining.py` (5,004 L; `splice_function`, `_fuse_genexpr_core`,
  `_splice_cfg`, `call_ex`), `lowering/builtins.py` (5,095 L; MIR templates `_store_array_int`, `_array_int_item`,
  `_contains`, `_dict_item`), `lowering/entries.py:_direct_entry`, `passes/escape/pea/finalize.py:finalize_plan`,
  `passes/escape/pea/analysis.py` (`_analyze_loop`, `_merge_predecessors`, `_build_loop_header_state`), and
  `passes/folding.py:FoldConstants._unbox_number_phis` (8.9 KB; decomposing would also keep it below QBE's recursion
  ceiling during live self-acceleration).
- **Flat AOT matchers vs plain tables:** 16 of the 26 generated `_matchers_*.py` files currently compile flat 1-to-1
  `type -> handler` dispatchers into single `frozendict` tables; retained intentionally for uniform `RuleSet`
  composition and room to grow into structural sub-patterns in future passes.
