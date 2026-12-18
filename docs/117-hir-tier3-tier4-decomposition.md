# 117 - HIR Tier 3 & Tier 4 Decomposition: Monolith Elimination & 4 KB JIT Readiness

> **Status:** Implemented and verified across all Tier 3 and Tier 4 `paal/hir` targets on `master` (commits
> `79f49c3`..`8d947de` over Tier 1/2 checkpoint `ee70d58` and original baseline `72b5c22`). Zero `paal/_rt/`
> changes (`H(...)` helper count remains 29); 100% codegen parity on `x/selfcompile.py`, measurable speedups across
> `ceval` frontend (-2.7%), self-accelerated JIT frontend (-2.6%), vault compile (-3.1% ceval / -2.1% JIT), and all
> four real-world `x/hirbench.py` workloads (`http_ping`, `marshal`, `json_stream`, `sql_render`), plus 0 differing
> modules in the CPython stdlib soak.

## 1. Goals & Scope

Following [docs/116](116-hir-matching-expansion-and-monolith-decomposition.md) (which converted the major `if`/`elif`
dispatch storms onto 26 AOT matchers and decomposed the Tier 1/2 monoliths), this phase targeted the remaining Tier 3
and Tier 4 structural monoliths and oversized procedural functions across `paal/hir` that sat far above the 4 KB
self-acceleration bytecode cap:

- **No forced pattern-matching:** Rather than shoehorning `RuleBuilder` into sequential/procedural code (lowering
  builders, PEA finalization, CFG splicing), each monolith was decomposed into focused domain subpackages, stateless
  helpers, and short-lived collaborators (lightly dependency-injection-ready, zero global mutable registries, zero GC
  cycles).
- **Codestyle cleanup:** Multiline compound `if (` clauses were normalized to one clause per line with `and`/`or` at
  line end and compound opening parens on their own line, matching the style introduced in `72b5c22`.
- **4 KB cap target:** Every refactored module and subpackage achieved **0 functions >= 4,096 B**, eliminating every
  function >= 12 KB across the entire `paal/hir` tree (`25` at `72b5c22` -> `11` at `ee70d58` -> `0` at `8d947de`).

---

## 2. Wave-by-Wave Summary

| Wave | Commit | Target(s) | Structural Outcome |
|---|---|---|---|
| **A1** | `79f49c3` | `passes/folding.py` | Extracted phi-unboxing and phi-folding passes (`_unbox_number_phis` 14.3 KB -> modular helpers) into `passes/foldphis.py`; 0 fns >= 4 KB. |
| **A2** | `104d5b6` | `matching/fusions.py`, `passes/escape/fusions.py` | Expanded declarative `FusionRuleSet` and decomposed `escape/fusions.py` into `passes/escape/fusions/` subpackage; 0 fns >= 4 KB. |
| **A3** | `14a9c5c` | `passes/escape/iters.py` (2,387 L) | Extracted shared iterator-use analyzer and decomposed into `passes/escape/iters/` subpackage; 0 fns >= 4 KB. |
| **B** | `d1a33df` | `passes/escape/pea/{finalize,analysis}.py` | Decomposed `finalize_plan` (25.2 KB single fn) into short-lived `_PlanFinalizer`; extracted `merging.py` and `loopanalysis.py` from `analysis.py` (`_analyze_loop` 17.1 KB); 0 fns >= 4 KB. |
| **C1** | `1ff2de4` | `lowering/builtins.py` (5,095 L, 13 fns >= 4 KB) | Decomposed into 12-module `lowering/builtins/` subpackage (`common`, `strings`, `bytes`, `structops`, `guards`, `dicts`, `contains`, `sets`, `seqs`, `arrays`, `ints`, `__init__`), preserving dynamic `emit_inline` hook via `common.emit_ll(...)`; 0 fns >= 4 KB. |
| **C2** | `9d98103` | `lowering/{mirlowering,entries,resuming,leaves,attributes}.py` | Extracted 5 stateless domain modules (`depsplan.py`, `arith.py`, `virtuals.py`, `fields.py`, `releases.py`) from `mirlowering.py` (4,148 L -> 2,694 L); decomposed `_direct_entry` (28.5 KB -> `_DirectEntryBuilder`), `emit_resuming` (12.2 KB), `_leaf`/`_compare` (9.1 KB / 6.1 KB), and `_store_field` (7.0 KB); 0 fns >= 4 KB across all 10 modules. |
| **D2** | `02efec9` | `lifting/attributes.py`, `runtime/{engine,compiling}.py` | Decomposed `_off_instance` (10.7 KB), `HirEngine._review` / `_finish_on_clean` (11.5 KB / 8.1 KB), and `compile_code` / `generate` (9.7 KB / 6.7 KB); 0 fns >= 4 KB across all 3 files. |
| **D1** | `8d947de` | `lifting/inlining.py` (5,004 L, 10 fns >= 4 KB) | Decomposed into 7-module `lifting/inlining/` subpackage (`common`, `polymorphic`, `splicing`, `genexpr`, `calls`, `core`, `__init__`), breaking `splice_function` (35.2 KB), `_fuse_genexpr_core._try_emit` (23.3 KB -> `_GenexprFuser`), `_splice_cfg` / `body_open` (13.3 KB / 7.6 KB -> `_CfgSplicer`), `call_ex` (11.0 KB), `_call_bound` (9.0 KB), `_meet_inline` (8.3 KB), `_splice_local_code` (7.6 KB), `_try_drop_pure_leaf_resumed` (5.3 KB), and `_call_ctor` (4.5 KB) with shared snapshot/rollback and parameter binding; 0 fns >= 4 KB (max 3,864 B). |

All 26 AOT matchers (`_matchers_*.py`) and 9 generated dataclass installers (`_dataclasses.py`) from
[docs/116](116-hir-matching-expansion-and-monolith-decomposition.md) remain intact and 100% `[unchanged]` idempotent
under `make gen`.

---

## 3. Three-Point Structural Census & A/B Benchmark Results

All A/B benchmarks were run sequentially on the same machine (Linux x86_64, 48 cores, CPython 3.15.3t PGO+LTO) against
an isolated detached git worktree at `ee70d58` (verifying `os.path.realpath(paal.__file__)` inside each worktree root,
sharing the identical `paal/_rt` binary since `git diff 72b5c22 -- paal/_rt/` is empty).

### 3.1 Structural & Bytecode Census (`paal/hir`, excluding `tests/`, `_dataclasses.py`, `_matchers_*.py`, `__annotate__`)

| Metric | Pre-Refactor (`72b5c22`) | End of Tiers 1/2 (`ee70d58`) | End of Tiers 3/4 (`8d947de`) | Total Delta (`72b5c22` -> `8d947de`) |
|---|---:|---:|---:|---:|
| Hand-written Python files | 112 | 156 | 196 | +84 |
| Files >= 3,000 lines | 8 | 4 | **1** (`ir/ops.py`) | **-7 (-88%)** |
| Files >= 2,000 lines | 14 | 8 | **4** | **-10 (-71%)** |
| Functions >= 20,480 B | 9 | 4 | **0** | **-9 (-100%)** |
| Functions >= 12,288 B | 25 | 11 | **0** | **-25 (-100%)** |
| Functions >= 8,192 B | 65 | 34 | **3** | **-62 (-95%)** |
| Functions >= 4,096 B | 137 | 108 | **42** | **-95 (-69%)** |
| Largest function (`co_code`) | 40,694 B | 35,150 B | **9,858 B** | **-75.8%** |
| Largest non-IR-def file | `lifting/lifter.py` (6,994 L) | `lowering/builtins.py` (5,095 L) | `lowering/mirlowering.py` (2,694 L) | **-4,300 L (-61%)** |

The only remaining file over 3,000 lines is `paal/hir/ir/ops.py` (3,528 L, declarative IR op definitions). Only 3
functions across the entire `paal/hir` codebase remain >= 8 KB (`lowering/calls.py:_remembered` 9,858 B,
`lowering/calls.py:_call_c` 9,054 B, `lowering/deoptemit.py:DeoptEmitter.emit_spliced_resuming` 8,538 B), and 0
functions remain >= 12 KB.

### 3.2 Offline Self-Compile Parity & Per-Stage Timing (`x/selfcompile.py --pkg paal/mir --arch amd64 --jobs 1 --top 0`)

| Metric | Baseline (`ee70d58`) | HEAD (`8d947de`) | Delta |
|---|---:|---:|---:|
| Compiled functions | 362 / 362 (100.0%, 0 err) | 362 / 362 (100.0%, 0 err) | **Exact parity** |
| Generated machine code | 1417.1 KB | 1417.1 KB | **0.0 KB (exact parity)** |
| HIR op mix | 13,931 typed (1,646 Leaf), 3,045 Generic | 13,931 typed (1,646 Leaf), 3,045 Generic | **Exact parity** |
| `decode` CPU | 0.160 s | 0.162 s | +1.2% |
| `lift` CPU | 0.415 s | 0.420 s | +1.2% |
| `hir_passes` CPU | 1.781 s | **1.733 s** | **-2.7%** |
| `lower` CPU | 2.453 s | **2.440 s** | **-0.5%** |
| `legalize` + `records` CPU | 1.801 s | 1.812 s | +0.6% |
| Total wall | 45.06 s | **45.05 s** | -0.02% |

### 3.3 Self-Acceleration Frontend & Vault Micro-Benchmark (216 `paal` functions + 24 vault relocatable compiles)

Run under pure `ceval` (3-run median) and live HIR self-acceleration (`hir_session(threshold=6, direct_entries=True)`,
default 4 KB cap, 3-run median after warmup):

| Stage | `ee70d58` ceval | `8d947de` ceval | Delta (ceval) | `ee70d58` JIT | `8d947de` JIT | Delta (JIT) |
|---|---:|---:|---:|---:|---:|---:|
| `lift` | 140.7 ms | 141.1 ms | +0.3% | 136.2 ms | 145.1 ms | +6.5% |
| `verify` | 22.5 ms | **21.9 ms** | **-2.7%** | 22.3 ms | **21.8 ms** | **-2.2%** |
| `passes` | 505.9 ms | **479.6 ms** | **-5.2%** | 505.1 ms | **476.4 ms** | **-5.7%** |
| `lower` | 344.4 ms | **343.1 ms** | **-0.4%** | 242.9 ms | **239.5 ms** | **-1.4%** |
| **Frontend total** | **1013.5 ms** | **985.7 ms** | **-2.7%** | **906.5 ms** | **882.9 ms** | **-2.6%** |
| `vault` compile (24 fns) | 2602.6 ms | **2522.8 ms** | **-3.1%** | 2501.8 ms | **2448.4 ms** | **-2.1%** |
| `vault` load (24 fns) | 7.3 ms | **3.8 ms** | **-47.9%** | 3.0 ms | **2.8 ms** | **-6.7%** |
| Self-accel opt / `[FL]` fns | -- | -- | -- | 219 / 46 (0 err) | **226 / 47 (0 err)** | **+7 opt / +1 `[FL]`** |

Per-area self-accelerated optimizing functions gained newly JITtable helpers in `passes/escape/pea/` (`6 -> 9 opt`),
`passes/escape/iters/` (`0 -> 1 opt, 1 [FL]`), and `lowering/mirlowering` + extracted modules (`46 -> 48 opt`), with
**0 `internal_errors`**.

### 3.4 Real Workloads (`x/hirbench.py real http_ping marshal json_stream sql_render --columns 'ceval,hir direct'`)

| Workload | `ee70d58` `hir direct` | `8d947de` `hir direct` | Speedup vs ceval (`8d947de`) | Delta (`hir direct`) |
|---|---:|---:|---:|---:|
| `http_ping` | 6,111,716 ns (0.65x) | **5,852,150 ns** | **0.62x** | **-4.2%** |
| `marshal` | 1,767,239 ns (0.38x) | **1,725,090 ns** | **0.37x** | **-2.4%** |
| `json_stream` | 3,592,988 ns (0.62x) | **3,502,476 ns** | **0.60x** | **-2.5%** |
| `sql_render` | 2,137,619 ns (0.43x) | **2,085,565 ns** | **0.42x** | **-2.4%** |

Compiled optimizing functions increased from `493` to `497` (`hir_first`: `203 -> 199`), generated code decreased from
`4,149 KB` to `4,091 KB` (-58 KB), and leaves to the interpreter dropped from `6,010` to `5,787` (-223 leaves; 0
internal errors, 1 expected `unsupported_op`).

---

## 4. Verification Matrix

Every check ran on commit `8d947de` with exit code 0:

| Check | Command | Result |
|---|---|---|
| Format, codegen, lint & types | `make fgc` | **0 issues** across 1,010 files (all 36 generated files `[unchanged]`) |
| Codegen idempotency | `make gen` (second pass) | **100% `[unchanged]`** across 26 matchers + 9 dataclass installers + `.gitattributes` |
| C runtime immutability | `git diff 72b5c22 -- paal/_rt/` | **0 lines changed** (`H(...)` helper count stays 29) |
| Full test suite | `./python -m pytest --skip-backends -n 32 paal` | **2,384 passed**, 5 skipped, 1 xfailed |
| Hookless runtime suite | `./python -m pytest --hookless -n 16 paal/tests` | **570 passed**, 27 skipped |
| Refcount torture (`--hir-refs 8`) | `./python -m pytest -n 16 --hir-refs 8 paal/hir/tests/garden paal/hir/matching/tests paal/hir/tests/test_escape.py paal/hir/vault/tests` | **166 passed** |
| Cross-arch, lifetime, self-accel, clean, lazy & independence | `./python -m pytest -n 12 paal/hir/tests/test_cross_arch.py paal/hir/tests/test_lifetime.py paal/tests/test_self_accel.py paal/tests/test_clean.py paal/hir/tests/test_lazy_imports.py paal/hir/tests/test_independence.py` | **48 passed** |
| CPython stdlib soak | `./python -m paal.tools.soak --direct-entries --jobs 16` | **24 modules, 0 differing** (2 known) |
