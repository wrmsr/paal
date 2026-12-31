# 148 - Value-Ranked Inlining & Retraction, Two-Stage Profitability Gating, and Round-Trip Wide-Int (`i128` / `u64`) Chains

- **Date:** 2026-12-31
- **Interpreter / Hardware:** CPython 3.15.3t (`--disable-gil --with-lto --enable-optimizations`), Linux `amd64` (Zen 2), release C11 `paal._rt` (30/30 helpers; zero new C helpers added).
- **Scope:** Three compiler/runtime architecture improvements motivated by comparing PAAL against Orochi (`#5` value-ranked inlining + post-lift retraction, `#4` two-stage breakeven profitability gating, and `#2` out-of-line 2-word `i128` cold paths & wrapping `u64` mask chains).

---

## 1. Summary of Changes

### 1.1 Value-Ranked Inlining Budget & Post-Lift Exact Retraction (`#5`)
- **Pre-lift priority planner (`paal/hir/lifting/inlining/planner.py`):**
  - Added `compute_block_depths` computing per-block loop nesting depth (distinct loop header spans) and conditional branch depth (non-`for_iter` forward branch spans, penalizing raise-only arms).
  - Added `plan_caller_splices` ranking candidate call/property/dunder/ctor splice sites by `(loop_depth, -cond_depth, is_virtual_or_ctor, -est_ops)` and reserving `inlining_state.budget.ops` for higher-value sites (`InliningState.reserved_for_higher` / `mark_site_visited`) so lexically earlier pre-loop or cold-branch calls no longer starve hot inner-loop splices. Cached decoded callee bodies in `InliningState.decoded_callees` so planning does not decode callees twice.
  - Added loop-depth-scaled callee size caps (`max_inline_instrs_loop=96`, `max_inline_instrs_nested_loop=120`, `nested_loop_caller_max_instrs=256`, `max_inline_lifted_ops_loop=105`, `max_inline_lifted_ops_nested_loop=135`) restricted in `spliceprofit.py` to pure read-only leaf callees (zero internal loops, zero call-outs, zero `StoreField`/`StoreMember`/`DeleteField` mutations) unless `has_virtual_arg` or varargs/varkw apply. Keeping stateful multi-`StoreField` >84-instr callees like `09_nbody_objects`'s `attract` as direct `[UB]` calls preserves `28.93 ms` runtime and avoids L1i code bloat (`33 KB` vs `91 KB` / `33.62 ms`).
- **Exact post-lift retraction (`paal/hir/ir/graphs.py`, `paal/hir/lowering/framelessplan.py`, `paal/hir/runtime/compiling.py`):**
  - Recorded `SplicedSiteRecord` (`no_gc=True`) entries on `Graph.spliced_records` during `splice_function`.
  - Added `frameless_block_overflow(graph, code)` and `choose_retracted_splices(graph, cfg, frameless_overflow_blocks=...)`. When splicing pushes a caller over `FRAMELESS_MAX_BLOCKS` or overshoots total spliced ops by `> 1.5x`, `build_graph` performs one bounded retry with `no_splice` retracting the lowest-value cold sites first to rescue `[FL]` frameless eligibility.

### 1.2 Two-Stage Breakeven Profitability Gating (`#4`)
- **Layer-0 configuration & Stage-1 bytecode triage (`paal/hir/runtime/profitconfig.py`):**
  - Added `ProfitabilityConfig`, `ProfitabilityVerdict`, `DEFAULT_PROFITABILITY_CONFIG`, `DISABLED_PROFITABILITY_CONFIG`, and `default_profitability_config()` (honoring `PAAL_HIR_PROFITABILITY=0`).
  - Implemented `check_pre_tier1_profitability` directly in Layer-0 using atomic `code_bytes(code)` and Python 3.15 inline-cache step tables (zero heavy compiler imports on worker/scratch threads and thin Vault boots). Conservatively refuses only loop-free `<module>` bodies and loop-free `IMPORT_NAME` / `LOAD_BUILD_CLASS` setup glue before Tier-1 (`hir_first`).
- **Stage-2 post-pass HIR breakeven cost model (`paal/hir/runtime/profitability.py`):**
  - Wired `evaluate_graph_profitability` right after `build_graph` and before `Lowerer`/`QBE`/`ASM` in both `paal/hir/runtime/compiling.py` and single-pass Vault `paal/hir/vault/reloc.py` (`persisting.py`, `engine.py`).
  - Excludes dead-end (`_dead_end_blocks`) and `Resumed` blocks, weights loops by `8 ** min(depth, 3)`, accounts for direct-entry `_call_stub` (`Call` / `CallEx virtual`), cached ABC/exact-type `IsInstance`, `MakeGen1`, `ForIter(kind='generator')`, `Yield`, and `Send`, and always protects callers waiting on callees (`held_back` / `fl_wait_states`), `[FL]`/`[UB]` functions with typed work, zero-`Generic` typed functions, and positive-body loops.
  - On `reason == 'unprofitable'`, `HirEngine._cannot` detaches `hir_first` (`keep_code=False`) so functions return cleanly to CPython 3.15's adaptive interpreter while weakly retaining small (`<= 512 B`) helpers' `ProfileStore` in `HirEngine._retired_profiles` (`CodeMap`) for caller splicing via `waitqueues.py`.
  - **Default policy:** Enabled by default in `paal.install()`; disabled by default in test harnesses (`hir_session`, `jit_session`, Vault `Phases`, and `PAAL_HIR_PROFITABILITY=0`). Updated `paal/tools/bench/bench.py` `_wait` to allow an `unprofitable` refusal on a 1-line harness wrapper while settling inner callees.

### 1.3 Round-Trip Wide-Int (`i128`) Cold Paths & Wrapping `u64` Mask Chains (`#2`)
- **Pure-`llpy` 2-word `i128` stubs (`paal/llpy/lib/ints.py`):**
  - Added `# cpy: none` 2-word signed 128-bit multiplication (`i64_mul128_into`), O(1) Knuth 2-limb 128-by-64 unsigned remainder (`u128_rem_u64`), and exact Python floor-mod (`i128_mod_i64`).
  - Registered 5 cross-arch (`amd64` + `arm64`) `@mir_fn` stubs (`ll_wide_mul_mod`, `ll_wide_mul_add_mod`, `ll_wide_mul_rshift_s59`, `ll_wide_mul_into`, `ll_wide_mod_from`) with zero C `_rt` additions (30/30 helpers unchanged).
- **HIR op, SSA fusion pass, lifter integration, and MIR lowering:**
  - Added `IntWideChain(Op)` (`mode in ('wrap_u64', 'wide_i128')`, `steps`, `always_wide`, `can_leave`, `SCRATCH = 2`) across `ops.py`, `optraits.py`, `verifyrules.py`, `inlining/common.py`, `framelessplan.py`, `profitability.py`, `rangerules.py`, `hoistrules.py`, and Vault `analyzerules.py` (plus `IntMask` immediate registration).
  - Added `FuseWideInts` pass (`paal/hir/passes/wideints.py`, wired before `HoistInvariants` in `pipelines.py`) fusing both unboxed `IntBinary` chains (hoisting intervening `LoadLocal`/`UnboxInt` and unwrapping side-operand `wrap_u64` trees) and already-boxed `big_ints` `BoxInt`/`MaterializeLocal`/`Const(i64)` -> `IntArithObj`/`IntBitop` -> `IntMask`/`UnboxInt` chains.
  - Added `find_wide_chain_sites` in `paal/hir/lifting/bigints.py` (wired through `LiftScope.wide_chain_sites`, `lifter/arith.py`, and `lifter/joins.py`) so same-block stack-only round-trip chains like `(res * b) % mod` keep loop-carried `res` and `b` as unboxed `Rep.INT` phis instead of promoting them to `IntArithObj`.
  - Extended `elide_dead_materialize_locals` (`paal/hir/passes/hoisting/boxelision.py`) to elide dead 1-arg scalar `MaterializeLocal` ops when every subsequent loop `BackEdge`/`ForIter` already tracks that local in `pending`, eliminating the final per-iteration `PyLong` allocation in 62-bit constant LCG loops.
  - Implemented `ArithLowering.emit_int_wide_chain` (`paal/hir/lowering/arith.py`, `corerules.py`): unchecked 64-bit wrapping MIR for `wrap_u64`, zero-alloc specialized fast+cold paths for `(a*b) % m`, `(a*b +/- c) % m`, and `(a*b) >> k`, and a general up-to-12-step `i128` lowering using branchless 2-word shifts/adds/subs/bitops + `mir.scratch`.

---

## 2. Verification

- **`make fgc`:** exit 0 (`fixdocstrings`, `ruff`, `gen` idempotent across all 50 generated files, `flake8`, `mypy` across 1,539 source files, all 7 `precheck`s including `TransitiveImportPrecheck` and `UnicodePrecheck`).
- **`_rt` helper budget:** `len(_rt.get_helper_addrs()) == 30 <= 30`; `test_llpy_lib_cpy_annotations` and `test_all_registered_stubs_assemble_cross_arch_via_text` (`amd64` + `arm64`) pass.
- **New feature test suites (all passing across normal, `--hir-refs 8`, `--hookless`, and cross-process Vault reload):**
  - `paal/hir/tests/test_value_ranked_inlining.py` (6/6)
  - `paal/hir/tests/test_profitability.py` (7/7, including Vault persistence gating)
  - `paal/hir/tests/test_wide_ints.py` (6/6, including 1,000+ signed/Knuth `mul_mod` cases, 50-bit `pow_mod`, 62-bit LCG, general 128-bit chains, and Vault reload)
- **Broad regression suite:** 322/322 passing across 20 test files (`test_tiers`, `test_basics`, `test_builtins`, `test_calls`, `test_ctor_splicing`, `test_passes`, `test_escape`, `test_refcounts`, `test_direct_entries` including the ptrace instruction-footprint test, `test_cross_arch`, `test_lifetime`, `paal/tests/test_clean.py` 18/18 with 0 scratch-segment leaks, `test_lifecycle`, `test_tsan`, `test_llpy`, `vault/tests/test_modern`, `vault/tests/test_soundness`).
- **CPython stdlib soak (`./python -m paal.tools.soak`, profitability ON by default):**
  - Standard 24-module quick set: **24/24 modules, 0 differing** (2 known), 2.4 min.
  - Additional targeted modules (`test_int`, `test_long`, and `test_builtin --compile-workers 0`): **0 differing**.

---

## 3. Benchmarks (CPython 3.15.3t PGO+LTO, Linux `amd64`)

### 3.1 Wide-Int Microbenchmarks (`#2`, median of 7, `threshold=2`, `direct_entries=True`)

| Workload | CPython 3.15.3t | PAAL HIR | Ratio | Speedup | Steady Deopts | `[FL]` |
| --- | ---: | ---: | ---: | ---: | ---: | :---: |
| `lcg_62` (200k, 62-bit LCG consts `& 0x3FFFFFFFFFFFFFF`) | 25.93 ms | **0.56 ms** | **0.021x** | **46.6x** | 0 | Yes |
| `hash_u32` (200k, `(h * 31 + c) & 0xFFFFFFFF`) | 19.69 ms | **1.27 ms** | **0.064x** | **15.5x** | 0 | Yes |
| `pow_mod_50` (5k reps, 50-bit modexp, 100-bit intermediate) | 43.70 ms | **9.74 ms** | **0.223x** | **4.5x** | 0 | Yes |
| `mul_add_mod` (200k, `(x * b + c + i) % m`, 100-bit intermediate) | 42.00 ms | **9.47 ms** | **0.225x** | **4.4x** | 0 | Yes |

### 3.2 `09_nbody_objects` (`#5` widened-cap purity check, median of 7, `25_000` steps)

- CPython 3.15.3t ceval: `218.18 ms`.
- PAAL HIR (`attract` kept as `[UB]` direct call, `move` spliced, `33 KB` code): **`28.93 ms`** (**7.5x faster than ceval**).

### 3.3 In-Repo `x/hirbench.py` (`glue`, `glue2`, `game`, `real`, profitability ON by default)

Command: `./python x/hirbench.py <suite> --columns "ceval,hir direct"` on idle Linux `amd64` with CPython 3.15.3t PGO+LTO (`< 1.00x` = faster than `ceval`):

- **`glue`:** `attr_sum` 0.29x, `method_sum` 0.18x, `filter_map` 0.25x, `slots_dot` 0.16x, `bimorphic` 0.10x, `dict_get` 0.37x, `call_chain` 0.01x.
- **`glue2`:** `make_objects` 0.44x, `kw_calls` 0.02x, `fstrings` 0.32x, `dict_items` 0.24x, `type_checks` 0.10x, `abc_checks` 0.04x, `gen_pipeline` 0.59x, `await_chain` 0.26x, `try_except` 0.21x, `str_methods` 0.67x, `attr_update` 0.43x.
- **`game`:** `nbody` 0.18x, `fannkuch` 0.16x, `spectral_norm` 0.03x, `binary_trees` 0.27x, `fasta` 0.57x, `mandelbrot` 0.04x, `ray_dc` 0.16x, `ray_nt` 0.17x, `records` 0.24x, `scheduler` 0.40x.
- **`real` (18 workloads, profitability ON vs `docs/147` baseline OFF):**
  - Compiles: **2,460** (down from 2,717, **-9.5%**), with **183** unprofitable functions refused cleanly and **0** errors.
  - Native code size: **11,768 KB** (down from 12,868 KB, **-8.5% / -1.1 MB**); attached functions: `{'hir': 1584, 'hir_first': 275}` (down from `{'hir': 1749, 'hir_first': 288}`).
  - Steady-state ratios (`hir direct/ceval`): `btreemap` 0.26x, `minitui` 0.29x, `goyaml` 0.35x, `minitui_pdcmark` 0.40x, `sql_render` 0.41x, `marshal` 0.43x, `reflect` 0.46x, `dataclasses` 0.47x, `qr` 0.47x, `btreeseq` 0.48x, `cbor` 0.52x, `json_stream` 0.58x, `jq` 0.58x, `docwrap` 0.63x, `abnf` 0.65x, `http_ping` 0.72x, `jmespath` 0.73x, `http_sha1` 0.92x.
