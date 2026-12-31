# 146 - QBE and AOT C Code Quality: Optimization Rounds and Independent Reviews

- **Date:** 2026-12-30
- **Repository Snapshot:** Post-Round-3 `HEAD` (`7b7fe3b8`); independent reviews conducted against `35f77738`
  (immediately after Rounds 1-2 and the promotion of `paal/tools/c`, prior to Round 3 `625dd5f2`)
- **Scope:** Performance and correctness assessment of `paal/qbe` (shared by both the Python JIT and the AOT C compiler)
  and `paal/tools/c` (the pure-Python C11+GNU frontend, C-IR optimizer, QBE backend, and ELF/Mach-O linker).

This document records the performance trajectory of `paal/tools/c` on top of `paal/qbe` from the first working
self-hosted CPython builds through three targeted optimization rounds (including building and benchmarking `paal/_rt`),
then consolidates the complete findings of **two independent reviews** performed against commit `35f77738`, and closes
with an assessment of both reviews and a prioritized execution roadmap.

---

## 1. Initial State: First Working AOT C Output on CPython 3.15.3

Once `paal/tools/c` (initially prototyped under `x/c`) could compile and pure-Python link all of CPython 3.15.3 (both
GIL and `--disable-gil` free-threaded builds plus extension modules), the first benchmark run compared those binaries
against the host's `GCC 13.3.0 -O3` (non-PGO, non-LTO, computed gotos enabled) on Linux `amd64` (median of 5 runs after
warmup; 9 runs for cold startup):

| Benchmark | `gcc -O3` GIL | `paal.c` GIL | Ratio | `gcc -O3` FT | `paal.c` FT | Ratio |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `startup` (`-c pass`) | 14.25 ms | 17.81 ms | **1.25x** | 15.70 ms | 24.69 ms | **1.57x** |
| `str_ops` | 74.60 ms | 113.48 ms | **1.52x** | 93.85 ms | 169.86 ms | **1.81x** |
| `json_rt` (`_json`) | 40.92 ms | 67.13 ms | **1.64x** | 46.79 ms | 88.63 ms | **1.89x** |
| `dict_120k` | 107.92 ms | 202.80 ms | **1.88x** | 135.83 ms | 270.56 ms | **1.99x** |
| `sort_120k` | 36.48 ms | 72.80 ms | **2.00x** | 41.86 ms | 88.83 ms | **2.12x** |
| `int_loop` (1.5M) | 276.26 ms | 814.85 ms | **2.95x** | 303.66 ms | 969.47 ms | **3.19x** |
| `oop_alloc` (120k) | 48.66 ms | 230.00 ms | **4.73x** | 57.18 ms | 275.91 ms | **4.83x** |
| `nbody` | 22.38 ms | 125.78 ms | **5.62x** | 32.00 ms | 149.63 ms | **4.68x** |
| `fib(28)` | 48.31 ms | 403.43 ms | **8.35x** | 57.39 ms | 428.98 ms | **7.47x** |
| **Geomean (excl. startup)** | **1.00x** | - | **2.97x** | **1.00x** | - | **3.07x** |

4-thread scaling (`4 x 400k int_loop` on 3.15.3t) already scaled linearly: `1012.5 ms -> 261.8 ms` (**3.87x**) vs `gcc
-O3`'s `322.7 ms -> 82.9 ms` (**3.89x**).

### Initial `objdump` diagnosis of the 1.5-2.0x vs 4.7-8.3x split

Disassembling `Python/ceval.o` immediately exposed three frontend/lowering bottlenecks inside
`_PyEval_EvalFrameDefault`:

1. **Flat `max_sites_per_fn = 16` inliner cap (`ir/passes/inline.py`):** `_PyEval_EvalFrameDefault` contains ~2,000 tiny
   `static inline` call sites; stopping after 16 left 443 calls to `_PyFrame_SetStackPointer`, 430 calls to
   `_PyFrame_GetStackPointer`, and 83 calls to `_Py_TYPE_impl` out-of-line.
2. **`InlinePass` rejected `AggType` parameters and returns:** In CPython 3.15, `_PyStackRef` is a 1-field `union {
   uintptr_t bits; }`, so 361 calls to `PyStackRef_AsPyObjectBorrow`, 119 to `PyStackRef_CLOSE`, 74 to
   `PyStackRef_FromPyObjectSteal`, and 70 to `PyStackRef_NULL` were skipped instead of folding to 1-2 instructions.
3. **Binary-tree `switch` lowering + `--without-computed-gotos`:** Every bytecode instruction traversed an ~8-deep
   unpredictable branch tree instead of a jump table.

---

## 2. Three Optimization Rounds (CPython and `paal/_rt`)

### 2.1 Round 1 (`f0317de`): Inliner scaling, `AggType` inlining, and QBE jump tables

Changes:

- **Tiered inliner budgets and O(N) splicing (`paal/tools/c/ir/passes/inline.py`, `driver.py`):** Replaced the flat 16
  site cap with tiered limits (uncapped tiny `static inline` `<= 32` IR insts up to a caller growth guard, medium
  `static inline` up to 512 sites, non-inline internal up to 64 sites), added a zero-block-split fast path for 1-block
  callees and deferred `Phi` retargeting, and ran a second inline + fold/CFG round.
- **`AggType` inlining and scalarized small `Blit`s (`inline.py`, `backend/qbelower.py`):** Enabled inlining of
  aggregate params/returns and lowered 1/2/4/8-byte `Blit`s to scalar load+store pairs so QBE's `mem.promote` promotes
  `_PyStackRef` temps into registers.
- **Dense `switch` -> QBE `jmptab` (`qbelower.py`):** Lowered dense switches (such as bytecode dispatch) directly to
  relative `.rodata` jump tables.

Rebuilt CPython 3.15.3 / 3.15.3t results vs `gcc -O3` (non-PGO/LTO):

| Benchmark | `gcc -O3` GIL | `paal.c` GIL (R0 -> R1) | Ratio (R0 -> R1) | `gcc -O3` FT | `paal.c` FT (R0 -> R1) | Ratio (R0 -> R1) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `startup` | 13.46 ms | 17.81 -> **14.51 ms** | 1.25x -> **1.08x** | 16.06 ms | 24.69 -> **20.22 ms** | 1.57x -> **1.26x** |
| `str_ops` | 78.06 ms | 118.7 -> **95.43 ms** | 1.52x -> **1.22x** | 91.25 ms | 165.2 -> **125.83 ms** | 1.81x -> **1.38x** |
| `json_rt` | 40.75 ms | 66.8 -> **54.89 ms** | 1.64x -> **1.35x** | 46.16 ms | 87.2 -> **67.98 ms** | 1.89x -> **1.47x** |
| `dict_120k` | 106.57 ms | 200.4 -> **153.72 ms** | 1.88x -> **1.44x** | 134.41 ms | 267.5 -> **195.31 ms** | 1.99x -> **1.45x** |
| `sort_120k` | 35.34 ms | 70.7 -> **58.70 ms** | 2.00x -> **1.66x** | 42.20 ms | 89.5 -> **69.31 ms** | 2.12x -> **1.64x** |
| `int_loop` | 277.66 ms | 819.1 -> **555.18 ms** | 2.95x -> **2.00x** | 312.97 ms | 998.4 -> **630.19 ms** | 3.19x -> **2.01x** |
| `oop_alloc` | 47.75 ms | 225.9 -> **146.41 ms** | 4.73x -> **3.07x** | 57.49 ms | 277.7 -> **175.53 ms** | 4.83x -> **3.05x** |
| `nbody` | 22.59 ms | 127.0 -> **83.95 ms** | 5.62x -> **3.72x** | 32.88 ms | 153.9 -> **99.72 ms** | 4.68x -> **3.03x** |
| `fib(28)` | 48.51 ms | 403.4 -> **281.59 ms** | 8.35x -> **5.81x** | 57.50 ms | 429.0 -> **306.59 ms** | 7.47x -> **5.33x** |
| **Geomean (excl. startup)** | **1.00x** | - | **2.97x -> 2.19x** | **1.00x** | - | **3.07x -> 2.16x** |

#### Isolating pure C runtime from bytecode dispatch

A follow-up diagnostic suite separating C runtime calls from Python bytecode loops showed that `oop_alloc`'s 3.07x
slowdown was almost entirely the interpreter loop (`py_slot_step` with zero allocation was `3.73x`), while pure C object
allocation (`c_slot_new`, `c_alloc_obj`) was already `1.09x-1.12x` on GIL. Disassembling 7 core FT object files revealed
why FT lagged GIL (`1.37x` vs `1.24x` geomean across 12 pure-C microbenchmarks):

1. **1,284 out-of-line `call __paal_read_tp` sites** (34 in `builtin_sum_impl` alone, 299 in `typeobject.o`, 339 in
   `unicodeobject.o`) because inline-asm thread-pointer reads lowered to a helper call that clobbered caller-saved regs.
2. **881 `call _Py_ThreadId` and 726 `call _Py_atomic_*` sites** left out-of-line because top-down 2-round inlining
   stopped at depth 2 while FT refcount/lock helpers nest 3-4 layers deep (`Py_DECREF -> _Py_IsOwnedByCurrentThread ->
   _Py_ThreadId -> readtp`).
3. **`Py_ALWAYS_INLINE do_lookup` not inlined in `dictobject.o`** (~149 asm lines, above the 96-inst cap), leaving an
   indirect `call *%rax` to `compare_unicode_unicode` on every dict probe.

### 2.2 Round 2 (`d7f0c57`, `7de159b`): Inline `readtp`, bottom-up inlining, and `always_inline` specialization

Changes:

- **First-class QBE `readtp` op (`paal/qbe/ops.py`, `amd64/*`, `arm64/*`):** Round-trippable `%r =l readtp` (`pinned=0`,
  GVN/GCM-hoistable) emitting `movq %fs:0` (amd64-linux), `movq %gs:0` (amd64-darwin), `mrs xN, tpidr_el0`
  (arm64-linux), and `mrs xN, tpidrro_el0` (arm64-darwin).
- **Bottom-up `InlinePass` + `always_inline`/`noinline` + fn-ptr specialization (`inline.py`, `decls.py`):** Ordered
  inlining bottom-up over the intra-module call graph, honored `__attribute__((always_inline/noinline))` (cap 512 IR
  insts), added a constant-`SymAddr` specialization bonus (cap 256 insts), spilled `> 32`-return inlined scalar results
  to avoid QBE's `NPRED = 63` parser limit, and lowered ARM64 `MemoryOrder.RELAXED` atomic loads/stores to plain
  `load`/`store` (Note: Review A later caught a volatile-atomic edge case in this lowering; see Section 3.1).
- **Single-store non-escaping `Alloca` forwarding (`ir/passes/fold.py`):** Dominance-checked O(N) forwarding so constant
  flags and function pointers passed to inlined helpers (`do_lookup(..., compare_unicode_unicode)`) fold cleanly.

Disassembly audit across 10 core `.o` files after Round 2: **0 remaining calls** to `__paal_read_tp`, `_Py_ThreadId`,
`_Py_atomic_*`, `do_lookup`, or `compare_unicode_unicode` (e.g., FT `builtin_sum_impl` dropped from 58 calls down to 1
hoisted `movq %fs:0`).

Pure-C runtime microbenchmarks (R1 `f0317de` -> R2 `7de159b` vs `gcc -O3`):

| Microbench | `gcc -O3` GIL | `paal.c` GIL | Ratio (R1 -> R2) | `gcc -O3` FT | `paal.c` FT | Ratio (R1 -> R2) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `c_str_ops` | 148.18 ms | 168.16 ms | 1.24x -> **1.13x** | 174.89 ms | 175.91 ms | 1.47x -> **1.01x** |
| `c_dict_build` | 12.11 ms | 14.02 ms | 1.19x -> **1.16x** | 18.34 ms | 19.14 ms | 1.24x -> **1.04x** |
| `c_alloc_obj` | 12.34 ms | 12.92 ms | 1.12x -> **1.05x** | 11.80 ms | 13.83 ms | 1.28x -> **1.17x** |
| `c_sum_ints` | 1.56 ms | 1.66 ms | 1.14x -> **1.06x** | 1.82 ms | 2.66 ms | 2.01x -> **1.46x** |
| `c_slot_new` | 34.50 ms | 37.01 ms | 1.09x -> **1.07x** | 33.81 ms | 39.85 ms | 1.26x -> **1.18x** |
| `c_sort_strs` | 14.32 ms | 18.55 ms | 1.29x -> **1.30x** | 19.32 ms | 21.52 ms | 1.17x -> **1.11x** |
| `c_json_dumps` | 38.86 ms | 47.87 ms | 1.29x -> **1.23x** | 49.56 ms | 57.51 ms | 1.35x -> **1.16x** |
| `c_sort_ints` | 31.12 ms | 37.78 ms | 1.29x -> **1.21x** | 35.61 ms | 41.79 ms | 1.17x -> **1.17x** |
| `c_dict_get` | 8.31 ms | 10.30 ms | 1.32x -> **1.24x** | 10.63 ms | 12.84 ms | 1.42x -> **1.21x** |
| `c_json_loads` | 39.47 ms | 54.48 ms | 1.45x -> **1.38x** | 42.53 ms | 52.31 ms | 1.52x -> **1.23x** |
| **Pure-C 10 geomean** | **1.00x** | - | **1.24x -> 1.18x** | **1.00x** | - | **1.37x -> 1.17x** |
| `c_slot_call` *(listcomp)* | 56.71 ms | 79.33 ms | 1.28x -> 1.40x | 92.57 ms | 132.42 ms | 1.36x -> 1.43x |
| `c_dictobj` *(listcomp)* | 58.12 ms | 77.07 ms | 1.28x -> 1.33x | 93.96 ms | 140.88 ms | 1.37x -> 1.50x |

On the full 9-benchmark suite, GIL geomean improved `2.97x -> 2.19x -> 2.12x` (`startup` reached **1.03x**, `str_ops`
**1.12x**), and FT `str_ops` hit **1.03x** (`startup` **1.12x**). However, FT's giant `_PyEval_EvalFrameDefault`
regressed (`fib(28)` `5.33x -> 6.26x`) because bottom-up inlining of multi-block FT refcount helpers inflated it from
3,409 to 8,623 blocks (44,156 asm lines, 18,781 `(%rbp)` spill refs vs GIL's 7,123). That led directly to adding a
multi-block caller block cap (`max_caller_blocks = 1536`) before compiling `paal/_rt`.

### 2.3 Compiling `paal/_rt` and Round 3 (`625dd5f2`, post-`35f77738`)

After `paal/_rt` was converted to C11 (docs/144) and `x/c` was promoted to `paal/tools/c`, all 18 `_rt` translation
units compiled, linked via pure-Python `ElfLinker`, and passed 1,638/1,638 `paal` tests.

Before Round 3, a 3-way interleaved benchmark (same `paal/_rt` sources) against `gcc -O3 -flto` (production `setup.py`
build) and `gcc -O3` (non-LTO) placed `paal.tools.c` at:

- **Direct `_rt` C microbenchmarks (12 workloads):** **1.17x** geomean (min) / **1.15x** (median) vs `gcc -O3 -flto`;
  **1.16x** (min) / **1.17x** (median) vs `gcc -O3`.
- **Steady-state JIT (`paal.tools.bench glue`, 7 workloads):** **1.00x** vs `gcc -O3 -flto` / **1.01x** vs `gcc -O3`.

Round 3 (`625dd5f2`) targeted the four concrete bottlenecks observed on `paal/_rt`:

1. **Conservative `load_opt` `_phi_by_bid` index (`paal/qbe/load.py`) + `always_inline` budgeting (`inline.py`):**
   Replaced `_def`'s linear scan over `_ilog` with a per-block phi dictionary and avoided bloating heavily-called
   `always_inline` functions (`deopt_eval_val`, 72 call sites) with large non-`always_inline` callees. All 72/72 sites
   in `deopt_vm.c` now inline cleanly into `hir_deopt_vm` and compile in ~9.5s (previously hung >120s).
2. **First-class hardware `ctz`/`clz` + SWAR `popcount` (`paal/asm`, `paal/qbe`, `paal/tools/c`):** Added `bsf`/`bsr`
   (amd64) and `rbit`/`clz` (arm64), round-trippable QBE `O.ctz` and `O.clz` with constant folding and GVN CSE, direct
   C-IR `UnaryOpKind.CTZ`/`CLZ`, and branchless 32/64-bit SWAR `popcount`. All 6 `__builtin_{ctz,clz}ll` sites in `_rt`
   now emit hardware `bsf`/`bsr`.
3. **Simple C-IR loop unrolling (`paal/tools/c/ir/passes/unroll.py`):** Constant-trip full unroll (`trip <= 8`) and 4x
   partial unroll for tiny runtime-bounded unit-step loops with an overflow-safe unsigned distance guard (`-O2`/`-O3`).
   (`paal/qbe` itself was intentionally left without loop unrolling.)
4. **Symbol visibility + IR-level LTO (`paal/asm`, `paal/tools/c/ir/link.py`, `driver.py`, `elflink.py`,
   `macholink.py`):** Added `SymbolVisibility` (`DEFAULT`/`HIDDEN`, ELF `STV_HIDDEN`, Mach-O `N_PEXT`, hidden-TLS
   `sym=0` relocs), `__attribute__((visibility(...)))` + `-fvisibility=hidden` + `-flto`, whole-program IR merging with
   structural `IrTypeDef` deduplication, TU-private renaming, visibility-based internalization + `SymAddr.extern`
   relaxation, and instruction-balanced `partition_ir_module` for 8-way parallel QBE codegen.

Full LTO build of `paal/_rt` (all 18 files): **30.9s total** (13.6s parallel FE + 1.1s merge + 10.0s whole-program IR
opt + 6.1s 8-way QBE CG + 0.17s link), shrinking **1,545 -> 456 functions** (1,089 cross-TU inlined/stripped), 32
deduplicated typedefs, **785 KB** `.so`, exporting only `PyInit__rt` (exact `.dynsym` parity with `gcc -O3 -flto`),
passing 182/182 core `paal` runtime tests.

3-way interleaved `paal/_rt` benchmark (min of 5 rounds micro / 3 rounds `glue`, quieter load window; pre-Round-3 per-TU
ratios shown alongside post-Round-3 LTO):

| Benchmark | `gcc -O3 -flto` | `gcc -O3` | `paal.c` LTO | vs `gcc -O3 -flto` (pre -> post) | vs `gcc -O3` (pre -> post) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `struct_pod_rw` | 59.48 ms | 61.62 ms | 62.47 ms | 1.00x -> 1.05x | 1.03x -> **1.01x** |
| `struct_gc_rw` | 36.84 ms | 36.75 ms | 38.39 ms | 1.02x -> 1.04x | 1.04x -> 1.04x |
| `rt_raw_words` | 18.91 ms | 18.99 ms | 20.03 ms | 1.00x -> 1.06x | 1.04x -> 1.06x |
| `gc_mutator_refops` | 7.92 ms | 7.86 ms | 8.61 ms | 1.08x -> 1.09x | 1.10x -> **1.09x** |
| `rt_calls_ex_kw` | 23.76 ms | 23.98 ms | 26.61 ms | 1.13x -> **1.12x** | 1.13x -> **1.11x** |
| `rt_eval_dispatch` | 40.42 ms | 38.60 ms | 45.96 ms | 1.12x -> 1.14x | 1.12x -> 1.19x |
| `gc_snapshot` | 3.70 ms | 4.03 ms | 4.35 ms | 1.25x -> **1.17x** | 1.15x -> **1.08x** |
| `rt_deps_plans` | 30.27 ms | 30.05 ms | 37.02 ms | 1.19x -> 1.22x | 1.20x -> 1.23x |
| `gc_bench_pin` | 0.59 ms | 0.62 ms | 0.75 ms | 1.27x -> 1.29x | 1.18x -> 1.22x |
| `gc_collect` | 2.93 ms | 3.23 ms | 3.98 ms | 1.31x -> 1.36x | 1.23x -> 1.23x |
| `rt_deopt_vm` | 8.25 ms | 12.89 ms | 12.60 ms | 1.27x -> 1.53x | 1.59x -> **0.98x** |
| `gc_concurrent_mark` | 1.20 ms | 1.42 ms | 1.90 ms | 1.45x -> 1.58x | 1.23x -> 1.34x |
| **Geomean (min)** | - | - | - | **1.17x -> 1.21x** | **1.16x -> 1.13x** |
| **Geomean (median)** | - | - | - | **1.15x -> 1.16x** | **1.17x -> 1.12x** |
| **`glue` geomean (min)** | - | - | - | **1.00x -> 1.00x** | **1.01x -> 1.02x** |

---

## 3. Two Independent Reviews of `paal/qbe` and `paal/tools/c` (`35f77738`)

Before Round 3 landed, **two completely independent technical reviews** examined commit `35f77738` - evaluating both
`paal/qbe` (as a shared scalar optimizing backend for the JIT and AOT C) and `paal/tools/c` against GCC and LLVM/Clang.
Because the reviews used different machines, reference compilers, benchmark methodologies, and instrumentation, they
complement each other remarkably well. Their complete assessments, measurements, correctness discoveries, and
recommendations are consolidated below.

### 3.1 Review A: Empirical Scalar + JIT-Corpus Audit & Correctness Probes

**Methodology:** Built CPython 3.15.3t and `paal/_rt` from `35f77738`, compiled seven diagnostic C kernels with
`paal.tools.c` (`-O3`, default FP/unwind), `GCC 14.2`, and `Clang 19.1.7` (both full `-O3` and scalar controls with
vectorization and unrolling disabled), linked all three into one native executable, verified identical outputs, and
interleaved 12 measured batches on a pinned AMD EPYC 9V74 vCPU. Independently instrumented `paal/qbe` across both 60
size-stratified fresh stdlib HIR functions (empty profiles) and the 11 archived optimizing-tier `opt_` IL captures, plus
cross-generated ARM64 Linux/Darwin code and object inspections and a dedicated correctness probe suite (which produced
20 failing checks even though the existing QBE test suite passed 1,805 tests).

**Overall verdict:** `paal/qbe` has graduated from a small backend into a genuinely competitive scalar optimizing
compiler. The biggest performance gaps stem not from architectural deficiencies, but from losing semantic facts at
interfaces between phases (builtins expanded too early, ABI aggregate copies created after memory passes, hints dropped,
volatility conflated with ordering).

#### Diagnostic scalar benchmark results (median ns/item, lower is better)

| Kernel | `paal` | `GCC -O3` | `Clang -O3` | `paal` / GCC scalar | `paal` / Clang scalar |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sum one field of 24-byte records | 0.558 | 0.506 | 0.288 | 1.10x | 1.12x |
| Same, conditional on a flag | 1.244 | 1.045 | 0.838 | 1.21x | 1.15x |
| Follow shuffled index chain | 4.946 | 4.363 | 4.404 | 1.08x | 1.12x |
| Eight-way switch dispatch | 6.982 | 5.755 | 6.912 | 1.23x | 1.10x |
| Count unquoted commas | 2.215 | 1.311 | 1.206 | 1.91x | 1.73x |
| Decode unaligned 64-bit words (`memcpy`) | 3.269 | 0.860 | 0.866 | 3.75x | 3.82x |
| Enumerate set bits using CTZ (per mask) | 267.479 | 14.895 | 17.407 | 17.73x | 16.90x |

- **3.78x proof-of-concept experiment:** Replacing `__builtin_memcpy(&x, p, 8)` (which forced a stack temp escape + libc
  call per iteration) with the compiler's *already existing* 8-byte `Blit` lowering dropped the unaligned-word decoder
  from **3.269 ns -> 0.865 ns** (matching GCC 0.860 ns and Clang 0.866 ns), with amd64 isel folding the load directly
  into an `xor` memory operand.

#### Mechanism scorecard vs GCC/LLVM

| Mechanism | Review A Assessment | Distance from GCC/LLVM |
| --- | --- | --- |
| SSA construction | **Strong** | Small |
| Global value numbering (`gvn.py`) | **Strong** | Moderate |
| Global code motion (`gcm.py`) | **Strong** | Moderate |
| Constant folding / copy & ext elimination | Good | Moderate |
| Alias analysis (`alias.py`) | **Limited** | Large |
| Load forwarding (`load.py`) | Surprisingly capable | Moderate |
| Dead-store elimination | **Limited** | Large |
| Scalar replacement of aggregates (SROA) | **Limited** | Large |
| Integer range / fact analysis | **Very limited** | Large |
| Loop optimization | **Limited** | Large |
| Register allocation (`spill.py` + `rega.py`) | **Strong for its size** | Moderate |
| Spill optimization (`stack.py`, cold sinking, remat) | **Strong** | Moderate |
| Instruction selection (`amd64/arm64`) | Good, uneven coverage | Moderate |
| Instruction scheduling | Minimal target modeling | Large |
| Branch optimization & cold layout | Good foundation | Moderate |
| Profile-directed codegen | Strong at HIR, limited at QBE | Moderate |
| Deoptimization support (`coldmap`) | **Excellent for JIT use case** | Specialized |
| Interprocedural optimization | Good in HIR, emerging in C | Large for AOT |

Review A strongly endorsed **keeping the existing `spill`/`rega` register allocator** (citing `docs/85` ablations
showing that evictions cluster around calls and local next-use scoring yielded almost nothing) and instead focusing on
reducing call/cold-path pressure.

#### Static JIT corpus census (after GCM, amd64)

| Metric | 60 fresh stdlib HIR bodies | 11 archived `opt_` IL captures |
| --- | ---: | ---: |
| Ordinary loads before -> after `load_opt` | 4,570 -> 4,525 | 6,592 -> 5,980 |
| Basic blocks after GCM | 10,586 | 14,637 |
| Conditional branches | 6,906 | 7,114 |
| Integer comparisons | 6,095 | 7,377 |
| Ordinary loads / stores after GCM | 4,185 / 7,349 | 5,977 / 9,303 |
| Calls (of which in `.cold` blocks) | 2,685 (1,323) | 3,328 (2,698) |
| Cold-map operations | 955 | 0 |
| Explicit QBE atomic operations | 131 | 0 |
| Integer multiplications | 119 | 247 |
| Integer divisions and remainders | **0** | **0** |
| MIR `atomic='relaxed'` loads / stores (pre-QBE) | **2,774 / 933** | - |

Key JIT takeaways:

- **Dominant currency of JIT code is comparisons, memory accesses, calls, and control flow** (and 0 integer divides in
  either corpus, making constant-division strength reduction strictly AOT-driven).
- Removing `load_opt` on the 60 fresh bodies barely shifted code size (`257,122 -> 257,389 B`) while taking ~72 ms out
  of ~6.9s compile time.
- The 3,707 MIR `atomic='relaxed'` ops are documented in `paal/mir/nodes.py` as TSan-only and lower to ordinary QBE
  loads/stores; before strengthening QBE memory optimizations, MIR must clearly classify which accesses must remain
  individually observable vs safely combinable.

#### Correctness bugs discovered by Review A (20 failing probe checks)

1. **Unused volatile and atomic loads silently disappear (`paal/qbe/rega.py:1471-1480`):** `void f(volatile unsigned *p)
   { (void)*p; }` lowers to `ldarw`, survives spilling, and is deleted by backward register allocation because `rega`
   preserves dead-result RMWs (`xchg`/`xadd`/`cmpxchg`) but drops `ldar*` when no register was requested. Both amd64 and
   arm64 emit an empty `ret`. Discarded atomic acquire loads fail the same way.
2. **ARM64 LSE silently loses acquire semantics on `wzr`/`xzr` (`paal/qbe/arm64/asmemit.py:542-558`,
   `emit.py:833-850`):** Discarding the result of an acquire `atomic_fetch_add_explicit` or `atomic_exchange_explicit`
   on Darwin arm64 (LSE) emits `ldaddal w2, wzr, [x0]` / `swpal w2, wzr, [x0]`. Per the ARM architecture specification,
   LSE instructions with `Rt == WZR/XZR` explicitly disable acquire semantics (confirmed in the Mach-O binary words).
   Needs a real scratch register whenever acquire ordering is required.
3. **Stack promotion loses integer sign/zero extension (`paal/qbe/mem.py:135-160`):** ```text export function l $sx(w
   %x) { @start %p =l alloc4 4 storew %x, %p %v =l loadsw %p ret %v } ``` Returns `4294967295` for `-1` (and the `=l
   loaduw` companion returns `0x300000007` instead of `7`) in both fast and optimizing modes. `mem.py` checks the
   *stored* class `k == KL` (`storew` yields `KW`) instead of the load's result class (`KL`). Also needs careful
   handling when a float store is reloaded as integer bits (bitcast at 32-bit or decline promotion).
4. **ARM64 relaxed `volatile _Atomic` reads fold away (`paal/tools/c/backend/qbelower.py:629-661`):** Two relaxed loads
   from `volatile _Atomic unsigned *` returning their difference compile on both ARM64 targets to constant `0` with zero
   memory reads, because `MemoryOrder.RELAXED` drops to an ordinary `O.load`, losing volatility. Ordering, atomicity,
   and observability/volatility must be modeled independently.
5. **Dormant load-hoisting bug in `load.py` (`load.py:216-255, 530-545`):** `load_opt` checks `bp.loop < cur_l.blk.loop`
   to hoist loads into shallower predecessors, but `Blk.loop` is 0 everywhere until `gvn.py:571` runs `fill_loop` later.
   Experimentally running `fill_loop` before `load_opt` broke loading `p[1]` into loading `p[0]` (sum on `{1, 5}`
   changed from `6` to `2`), because `_rebase` moved the field displacement into `sl.off` and `_load` rebuilt the
   address without re-adding `sl.off`.
6. **Inaccurate ARM64 asynchronous `.eh_frame` rows (`paal/qbe/arm64/asmemit.py:768-794`):** On a variadic function with
   a 2 KiB local, the prologue moves `SP` 12 times before updating CFA (e.g., at `0x08` CFA is `SP+16` while the FDE
   reports `SP+0`; at `0x38` `SP` moved 2,240 bytes while the FDE still says `SP+192`).
7. **Three C-toolchain correctness bugs:**
   - `__builtin_bswap16(0x10000u)` returns `256` instead of `0` (`builtins.py:478-491` shifts before truncating to 16b).
   - `-9223372036854775807L % 3L` evaluates to `-511` instead of `-1` (and `div64` loses low bits) across three files
     (`ir/passes/fold.py:80-98`, `frontend/constexpr.py:148-157`, `preprocess/native/ppexpr.py:219-235`) because they
     use Python `int(a / b)` through IEEE-754 float instead of integer-only truncation like `paal/qbe/fold.py:86-96`.
   - Two `__builtin_frame_address(0)` calls in the same activation compare unequal (`0` instead of `1`) because
     `builtins.py:199-201` allocates a fresh stack slot per call.

#### Major optimization opportunities highlighted by Review A

- **A. Preserve builtins & cap large copies:** Lower `ctz`, `clz`, `popcount`, `bswap`, rotate, small `memcpy`, and
  `__builtin_expect` properly. Also cap `simpl.py` blit expansion: a 4 KiB struct copy currently expands into 512
  load/store pairs (**7,080 bytes** of amd64 code vs 60 B in GCC and 28 B in Clang).
- **B. Small-aggregate SROA:** `long sum(Pair a) { return a.x + a.y; }` emits a 32-byte frame and **8 stack accesses**
  vs GCC's `lea rax, [rdi+rsi]; ret`, because the frontend copies into an alloca and `abi1` materializes another slot
  after memory passes have finished.
- **C. Small integer fact propagation (favorite shared JIT/AOT win):** Extend `_Gvn.zeroval` (`gvn.py:204-237`) with
  known-zero/known-one bits, known booleans, small-constant equality, and single unsigned intervals on dominating branch
  edges (folding `(x & 63) < 64` and `if (x < 10) ... x < 20` - directly applicable to JIT tagged pointers, refcounts,
  immortal checks, and version guards).
- **D. Memory optimization, pass ordering, and quadratic walk bound:** `unsigned x = p[i]; return x ^ p[i];` reads twice
  because `load_opt` runs before GVN merges the two address expressions. Also add local backward DSE, call memory-effect
  summaries, and a conservative walk budget in `load_opt`, which currently exhibits exact $N(N-1)/2$ scaling on
  straight-line loads at distinct offsets:

  | Straight-line loads | Alias queries | `load_opt` time | | ---: | ---: | ---: | | 128 | 8,128 | 11.9 ms | | 256 |
  32,640 | 48.7 ms | | 512 | 130,816 | 223.7 ms | | 1,024 | 523,776 | 1,027.6 ms |

- **E. Basic induction-variable optimization & loop rotation:** Eliminate `imul rdx, rcx, 24` inside 24-byte record
  scans via simple counted-loop rotation and affine address strength reduction.
- **F. Branch likelihood & restricted shrink wrapping:** A guarded fast-return (`if (__builtin_expect(x == 0, 0)) return
  (slow(x) + p) ^ q; return x + 1;`) executes **19 instructions** on the fast path in Paal vs 5 in GCC and 6 in Clang
  (saving callee-saved regs eagerly, extending the boolean, and retesting it). Collapse the boolean chain, carry
  unlikely hints, and consider restricted shrink wrapping once async unwind rows are accurate.
- **Explicitly deferred:** autovectorization, full MemorySSA, generalized SCEV, polyhedral transforms, allocator
  replacement, detailed per-uarch scheduling, and whole-program LTO.

---

### 3.2 Review B: Idiom-Isolated Micro-Analysis & Pass-Wrapper Experiments

**Methodology:** Built CPython 3.15.3t and `paal/_rt` from `35f77738`, mapped every pass in `paal/tools/c` (5 C-IR
passes) and `paal/qbe` (~25 single-run passes) against GCC/LLVM equivalents, benchmarked eight isolated C idioms plus
four targeted follow-up suites (`clz.c`, `ref.c`, `rot.c`, and pass-wrapper ablations) against `GCC 13.3.0 -O0..-O3` on
an Intel Xeon 2.10 GHz VM (best of 5 runs), inspected emitted amd64 and arm64 assembly, and tested surgical fixes via
non-invasive assembly rewriters and driver wrappers.

**Overall verdict:** The core 10% architecture holds up cleanly. The gap to `gcc -O2` (already present at `gcc -O1`, and
on 6/8 idiom tests even slower than `gcc -O0`) comes from ~12 local shortcuts across five areas: one amd64 emission
pattern (`setcc`), shallow compare canonicalization, straightforward C lowering, top-tested loops + single pre-GVN load
pass, and missing attribute/alias channels.

#### Eight single-idiom micro-tests (best of 5, ms, lower is better)

| Test | `paal` | `gcc -O0` | `gcc -O2` | `paal / gcc -O2` |
| --- | ---: | ---: | ---: | ---: |
| Zero-init 1 KB local (`long buf[128] = {0}`) | 867 ms | 30 ms | 30 ms | **29x** |
| 8-byte `memcpy` reads | 60 ms | 52 ms | 6 ms | **10x** |
| `% 10` and `/ 10` (`itoa`) | 338 ms | 230 ms | 67 ms | **5.0x** |
| List walk (`unlikely()` + `!pred`) | 581 ms | 209 ms | 167 ms | **3.5x** |
| Byte classification (`c >= '0' && c <= '9'`) | 196 ms | 159 ms | 73 ms | **2.7x** |
| `clz` + pointer difference | 134 ms | 202 ms | 51 ms | **2.6x** |
| One-word struct by value (`ref_t`) | 175 ms | 137 ms | 129 ms | **1.4x** |
| Open-addressed hash probe | 118 ms | 148 ms | 93 ms | **1.3x** |

Follow-up isolated benchmarks:

- **`clz.c` (bit ops):** `bsr` 594 ms vs 25 ms (`gcc -O2`); `ctz` 685 ms vs 10 ms; `bswap64` 248 ms vs 42 ms; SipHash
  rotate (`(x << b) | (x >> (64 - b))`) 394 ms vs 160 ms.
- **`ref.c` (struct call chains):** 1-word `{ unsigned long }` = 325 ms (default FP) / 220 ms (no FP) vs 208 ms GCC;
  2-field `{ int x, y }` = 2,760 ms (default FP) / **2,452 ms** (no FP) vs **626 ms** GCC (**3.9x** due to a
  store-forwarding stall: two 4-byte stores read back as one 8-byte load in `ret`).
- **`rot.c` (hand-rotated loop):** `sum_for` = 138 ms vs 102 ms GCC; hand-rotated `if (i < v->len) do ... while` = **102
  ms** vs 101 ms GCC (exact parity!).

#### Correctness bugs discovered by Review B

1. **`__int128`, `__int128_t`, `__uint128_t` silently compile as 64-bit (`frontend/typeresolve.py:183, 274`):**
   `sizeof(__int128)` is 8 and `((unsigned __int128)a * b) >> 64` returns garbage instead of raising `TypeCheckError`
   (dangerous when configure-generated headers define `HAVE_GCC_UINT128_T` / `HAVE_UINT128_T`).
2. **`long double` ABI mismatch on Linux (`frontend/typeconv.py:70`, `targets.py:169`):** Sized/aligned as 16 bytes, but
   lowered as a 64-bit IEEE `double`, breaking libc interop (`strtold` + `%Lf` printed `-nan` and garbage; amd64-linux
   expects 80-bit x87 in `st(0)`/memory, arm64-linux expects IEEE binary128 in `v0`; darwin-arm64 is already plain
   double). Needs diagnostics and/or edge conversions (`fldt`/`fstpl` & `fldl`/`fstpt` on amd64;
   `__extenddftf2`/`__trunctfdf2` on arm64-linux).
3. **Dormant and broken load-hoisting in `load.py` (`load.py:216, 248, 537`):** Independently found the exact same
   `Blk.loop == 0` and missing `sl.off` in `_load` bug as Review A (`nd->arr` at offset 16 hoisted as `movq (%rdi),
   %rax`). Also noted that after GVN, an inserted hoist phi can remain trivial (`%ld.7 = phi @entry %ld.8, @do_cond_1
   %ld.7`) and needs trivial-phi cleanup.

#### Surgical high-ROI findings and live experiments in Review B

1. **amd64 `setcc` false dependency (`paal/qbe/amd64/emit.py:217, 221`, shared with JIT):** `set{cc} %B=; movzbl %B=,
   %W=` merges into the destination register, creating a loop-carried false dependency on modern Intel/AMD cores (which
   do not rename low-byte registers separately). Rewriting those 11 pairs in `bench.c` to `movl $0, %Rd; setcc %Rb`
   (without touching any other instruction!) took:
   - **List walk: `560 ms -> 168 ms`** (vs `167 ms` `gcc -O2`!).
   - **Byte classification: `198 ms -> 136 ms`**.
   Fix: `movl $0, %W=; set{cc} %B=` (always legal, 1-line template change) or `xorl %W=, %W=` before `cmp` when dest is
   not a compare operand (1 byte shorter, zero `movzbl`).
2. **GVN compare algebra (`paal/qbe/gvn.py:368`):** `unlikely(p == 0)` (`__builtin_expect(!!(p == 0), 0)`, used across
   mimalloc and CPython) currently emits **12 instructions** (three `setz`/`movzbl`/`testl` layers + `movslq` + `testq`
   + `jnz`) vs **2 instructions** in GCC. `util.cmpwlneg` already exists (only called in tests!). Five small in-place
   rules in `_dedupins` collapse the whole chain:
   - `ceq{w,l} (cmp a, b), 0` -> `cmpwlneg(cmp) a, b` (integer compares only; float has NaN).
   - `cne{w,l} (cmp a, b), 0` -> `cmp a, b`.
   - `xor (cmp a, b), 1` -> `cmpwlneg(cmp) a, b` (integer compares).
   - `ext{s,u}{b,h,w} (cmp a, b)` -> same compare with result class `l`.
   - `ext` of a matching load (e.g., `extub (loadub p)`) -> widen load class to `l`, turn `ext` into copy.
3. **`ifconvert` destroying short-circuit `&&`/`||` (`paal/qbe/ifopt.py:293, 314`):** `ifconvert` turns `a < 10 && b !=
   0` into `sel` feeding `jnz` (11 instructions, `cmovz`) *before* `thread_phi_branches` runs (4 instructions when
   disabled). Turning off if-conversion alone took byte classification **`182 ms -> 119 ms`** (and combined with
   `setcc`: **`116 ms`**, list walk **`161 ms`**). Fix: in `_okjoin`, refuse joins whose phi is used only by the block's
   own `jnz`; in `_convert`, emit `and`/`or` instead of `sel` when one phi arm is constant `0`/`1` and the other is
   boolean; add GVN range collapse `c >= '0' && c <= '9'` -> `(c - '0') <=u 9`.
4. **Division, remainder, and pointer subtraction (`exprs.py:841`, `simpl.py:106`, `gvn.py:423`):**
   - Pointer difference (`b - a`) currently emits `idivq` for every element size > 1; since the difference is an exact
     multiple of `2^k * m` (`m` odd), lower directly to arithmetic shift by `k` + multiply by `m^-1 mod 2^64`.
   - Signed division by `2^k` in `simpl.py` (4 ops); 32-bit division by any constant via 64-bit magic multiply; 64-bit
     constant division via new `umulh`/`smulh` ops (which also unlock real `__int128` multiply); mark constant
     `div`/`rem` (divisor not `0`/`-1`) pure, rewrite `rem x, c` -> `x - (div x, c) * c`, and share dominating
     non-constant `div`/`rem`.
5. **Memory builtins & zero-init (`builtins.py:233`, `qbelower.py:756`, `simpl.py:60`):**
   - Expand constant-size `<= 64B` `memcpy`/`memmove`/`memset` (both `__builtin_` and plain spellings, respecting
     `-fno-builtin`/`-ffreestanding`), small `memcmp(...) == 0` via xor/or chain, literal `strlen` to constant.
   - Replace `ZeroMem > 64B`'s 1-byte-per-iteration loop (5 insts/byte -> **867 ms vs 30 ms**) with a libc `memset` call
     (hosted) or 8-byte word loop (freestanding), and cap `simpl._blit` (currently uncapped: 64 KiB copy = ~16,000
     insts).
6. **Remaining bit ops:** Add `bswap` (`bswap`/`rev`) and `rotl`/`rotr` (`rol`/`ror` + GVN `or (shl x, c), (shr x, N-c)`
   recognition), plus `popcnt` gated on `cpu_caps` (alongside `ctz`/`clz` already added in Round 3).
7. **Aggregates across ABI boundary:** Three concrete designs:
   - (a) Scalarize `<= 8B` integer/pointer/float aggregates in the C frontend (`l`/`d`/`s` + shifts/masks; covers
     `_PyStackRef` and `{int, int}` with zero backend change);
   - (b) Rerun `fill_alias` + `load_opt` + `mem.coalesce` after `abi1` (allowing physical registers in `fill_alias`,
     covering 16B aggregates and call sites, skipped for JIT);
   - (c) Split `abi1` so eightbyte classification runs before memory passes.
8. **Loop rotation & branch polarity (`stmts.py:383, 431`, `qbe/emit.py:55`):** Rotating `while`/`for` into `if (c) do
   body while (c)` creates a non-speculative preheader and halves loop branches (`138 ms -> 102 ms`). Also fix
   `emit.branch_targets`: when neither successor is the fallthrough block, pick the higher `Blk.loop` target as the
   conditional branch so the back edge takes 1 branch and the unconditional `jmp` moves to exit.
9. **Loads & index-aware aliasing (`alias.py`, `gcm.py:699`, `driver.py`):**
   - Add an index term (`base + index * scale + offset`) to `fill_alias`: fixes `a[i]` double-loading in one pass,
     survives `gcm._sinkref` address clones, and proves `a[i]` vs `a[i+1]` non-aliasing.
   - Repair `_load` (`+ sl.off`), enable `fill_loop` before `load_opt`, add an optional second alias/load/GVN/GCM round
     for AOT (which removed duplicate `o->n->key` and in-loop `a[i]` loads in experiments), and fold trivial phis.
10. **Minimal alias & effect side table (mirroring `coldmap`):**
    - `_Noreturn`/`noreturn`/`abort`/`exit` -> end block with `hlt` + `.cold` (frontend-only; eliminates callee-save
      spills across `die()`).
    - `const`/`pure` (and known libc `strlen`/`memcmp`) -> non-clobbering in `load_opt`; `const` deduplicable in GVN.
    - `malloc` attribute -> local-like fresh alias class with escape tracking.
    - Distinct C global symbols -> `NO_ALIAS` under a C-driver context option.
    - Skip TBAA (moderate gain, broad plumbing, high risk with existing C).
11. **Branch hints & inline tail duplication (`emitfn`):**
    - Map `_Noreturn` and `__attribute__((cold))` to `.cold`, but add a softer `.unlikely` suffix for `__builtin_expect`
      and `[[unlikely]]` (affects layout, successor order, and if-convert veto without `.cold`'s 1-weight spill
      penalty). Look through `__builtin_expect` in branch conditions to avoid the `long` extension.
    - In both `emitfn` loops, emit tiny `ret` and `jmptab` jump targets inline at unconditional `jmp` sites: removes
      taken branches on early returns AND turns factored computed-goto dispatch into per-handler indirect jumps (fixing
      interpreter BTB sharing without exploding CFG edges or hitting `NPRED = 63`!). Drop `jmptab` range check when
      default is unreachable.
    - Optional `tailcall` terminator later (needed for CPython `--with-tail-call-interp`).
12. **Register allocation & smaller codegen items:**
    - `gcm._sinkref` (`gcm.py:699`) currently clones an instruction even when the original stays live (duplicating a
      loop `add` into the exit block); require the original to die.
    - Post-RA copy forwarding + dead copy removal (cleans loop-carried phi moves and exit `mov` chains).
    - **amd64 RMW folding** (`mov; add; mov` -> `addq $1, (%rdi)`) - shrinks every inline refcount update in JIT + C.
    - Multiply by `2^k +/- 1` as shift + add/sub (`h * 33` hash loop `404 ms -> 303 ms`).
    - Move `cmp` adjacent to `sel0` (fixes `x < 0 ? -x : x` materializing condition across `neg`).
    - Drop redundant `extuw` after 32-bit ops; widen `int` index IVs in frontend where overflow is UB.
    - Block-local backward DSE for non-stack stores; omit leaf frame pointers by default (unless `-g` or
      `-fno-omit-frame-pointer`; `175 -> 130 ms` on small leaf); inline single-call-site `static` functions regardless
      of the 48-inst cap.
    - **Explicitly deferred:** vectorization, unrolling, PGO for AOT, a new allocator, general PRE/CCP/VRP, TBAA, uarch
      scheduling, shrink-wrapping, and float fast-math.

---

## 4. Assessment of the Two Reviews & Execution Plan

### 4.1 High-confidence convergence

Where both independent reviews arrived at the exact same diagnosis without seeing each other's work, confidence is near
100%:

1. **Architecture & allocator:** Both confirm `paal/qbe`'s SSA + GVN/GCM + `load_opt` + `spill`/`rega` design is sound
   and explicitly advise **against** replacing the register allocator or chasing vectorization, full MemorySSA, TBAA, or
   uarch scheduling.
2. **Dormant `load.py` bug:** Both independently discovered that `Blk.loop == 0` disables load hoisting today and that
   enabling it triggers a real wrong-address bug in `_load` (`sl.off` dropped after `_rebase`).
3. **Top AOT cliffs:** Both pinpointed the exact same outliers - early builtin expansion
   (`ctz`/`clz`/`popcount`/`bswap`/ rotate), unexpanded small `memcpy`/`memset`, uncapped `simpl._blit` expansion,
   `ZeroMem > 64B` byte loops, `<= 8B` aggregates round-tripping the stack across `abi1`, top-tested loops without
   rotation, `a[i]` double-loading because `load_opt` runs before GVN without indexed alias analysis, and dropped
   `__builtin_expect`/attribute facts.

### 4.2 Unique wins from each review

Having two independent reviews caught critical issues that either review alone missed:

- **Unique to Review A (critical for free-threaded correctness & JIT focus):**
  - The three high-severity QBE/concurrency bugs: `rega.py` deleting dead volatile/`ldar*` loads, ARM64 LSE `wzr`/`xzr`
    silently dropping acquire semantics, and `mem.py` losing `loadsw`/`loaduw` integer extensions on promotion.
  - The ARM64 relaxed `volatile _Atomic` elision bug and the MIR census showing 3,707 `atomic='relaxed'` ops and **0
    integer divides** across JIT code.
  - ARM64 prologue async `.eh_frame` CFA lag, `load_opt`'s $N(N-1)/2$ alias-query scaling, and the three C-frontend bugs
    (`bswap16`, 64-bit signed `/` & `%` float truncation across 3 files, `__builtin_frame_address(0)`).
- **Unique to Review B (massive surgical codegen payoffs):**
  - The **amd64 `setcc` false dependency** (`560 -> 168 ms`, affecting JIT as well as AOT - a single-line emitter win!).
  - **`ifconvert` eating branch-only phis** before `thread_phi_branches` (`182 -> 119 ms`) and **GVN compare algebra**
    using already-written `util.cmpwlneg` (`unlikely(p == 0)` 12 -> 2 instructions).
  - **`emit.branch_targets` polarity** on rotated loops, **`gcm._sinkref` cloning live ops**, **amd64 RMW folding** for
    inline refcounts, **computed-goto `jmptab` inline tail duplication** (solving interpreter BTB sharing cleanly), the
    **`{int, int}` store-forwarding stall**, **pointer-diff shift + inverse multiply**, **`.cold` vs `.unlikely`**
    distinction, and the **`__int128` / `long double`** ABI bugs.

### 4.3 Status against current `HEAD` (`7b7fe3b8`)

Round 3 (`625dd5f2`, committed after `35f77738`) already closed several items flagged by both reviews, while leaving
others partially or fully open:

| Item from Reviews | Current Status at `7b7fe3b8` |
| --- | --- |
| Hardware `ctz` / `clz` + branchless `popcount` | **Closed** (`O.ctz`/`O.clz` in QBE + `bsf`/`bsr`/`rbit+clz` + SWAR `popcount`; hw `popcnt` via `cpu_caps` still optional) |
| `load_opt` `_ilog` quadratic phi scan (`deopt_vm.c`) | **Closed** (`_phi_by_bid` index; `deopt_vm.c` compiles in 9.5s); $N(N-1)/2$ alias-query walk budget still **Open** |
| Simple IR-level LTO + `-fvisibility=hidden` | **Closed** for multi-TU builds (`paal/_rt` 1,545 -> 456 fns, 30.9s, sole export `PyInit__rt`). Both reviews deferred LTO as low-ROI compared to local codegen, which is fair for general single-TU gaps - yet because compile and link share one Python process, simple IR LTO took ~400 lines and immediately gave us GCC `.dynsym` parity, cross-TU inlining, and GOT elimination on `_rt`. |
| Simple C-IR loop unrolling | **Closed** at C-IR level (`unroll.py`); `paal/qbe` loop transforms remain **Open** as intended |
| All 11 P0 correctness bugs (Section 3.1 + 3.2) | **Open** - top priority |
| `setcc`, compare algebra, `ifconvert`, `memcpy`/`ZeroMem`/`Blit` cap, pointer diff, loop rotation, `.cold`/`.unlikely`, `alias` index term, `<= 8B` SROA, `bswap`/`rot`, `jmptab` duplication | **Open** - massive remaining upside |

### 4.4 Reconciling points of divergence

1. **Shrink wrapping (Review A: P3) vs `.cold` spill sinking + `_Noreturn` (Review B: skip):** Review B has the sharper
   short-term trade-off: mapping `_Noreturn` -> `hlt` + `.cold`, fixing `__builtin_expect`'s 12-instruction boolean
   chain, and adding `.unlikely` capture most of the fast-path win with zero unwind-table risk. Defer shrink wrapping
   until both amd64 and arm64 emit instruction-accurate async `.eh_frame` rows.
2. **Induction-variable strength reduction (Review A: P2) vs scaled addressing (Review B: skip):** Start with loop
   rotation + `emit.branch_targets` polarity (which both agree is small and high-payoff). Defer general IV strength
   reduction unless non-power-of-two stride loops (like 24-byte struct scans) show up hot in real profiles.
3. **Integer fact propagation (Review A: favorite shared JIT/AOT win) vs lean GVN compare algebra (Review B):** These
   layer cleanly in sequence: implement Review B's tiny GVN compare algebra (`cmpwlneg`, `ext(cmp)`, `ext(load)`, `and`
   range collapse) first for immediate payoff on `unlikely()` and C/JIT guards, then extend `_Gvn.zeroval` with Review
   A's compact known-bits and unsigned-interval facts where JIT guards demonstrably benefit.
4. **Aggregate scalarization (3 options in Review B):** Start with **Option (a)** (frontend scalarization of `<= 8B`
   integer/pointer/float aggregates) - small, self-contained in `paal/tools/c`, immediately fixes `_PyStackRef` and
   `{int, int}` store-forwarding stalls with zero JIT compile-time cost. Consider Option (b) (AOT-only post-`abi1`
   memory rerun) later if 16-byte value structs prove hot.
5. **Constant 64-bit division (`umulh`/`smulh`):** Review A's JIT census (0 divides in JIT code) confirms this is purely
   AOT. Sequence the zero-backend-op wins first (pointer-diff shift + odd inverse multiply, signed pow2 in `simpl.py`,
   32-bit magic multiply), and add `umulh`/`smulh` later (pairing nicely if/when real `__int128` is implemented).
6. **Relaxed atomics & volatility:** Before enabling any stronger memory pass in QBE, fix volatile-vs-relaxed separation
   in `qbelower.py`, fix `rega.py` dead `ldar*` preservation, fix ARM64 LSE `wzr`/`xzr`, and audit MIR's 3,707
   `atomic='relaxed'` accesses to verify which rely on optimizer barriers vs owner-local invariants.

---

### 4.5 Prioritized 4-Slice Execution Roadmap

#### Slice 1 - P0 Correctness Sweep (all 11 bugs + regression suite)

- **`paal/qbe`:**
  1. Preserve dead-result `ldar*` / must-execute volatile loads in `rega.py` (with safe scratch allocation).
  2. Allocate a real scratch register (never `wzr`/`xzr`) for ARM64 LSE acquire RMWs in `arm64/asmemit.py` and
     `emit.py`.
  3. Fix `mem.py` stack promotion to check the *load* result class for `loadsw`/`loaduw` (and guard float->int
     bitcasts).
  4. Fix `_load` in `load.py` to add `sl.off` to the rebuilt address (before ever enabling `fill_loop` ahead of
     `load_opt`).
  5. Emit per-SP-change CFA rows in ARM64 prologues/epilogues (`arm64/asmemit.py`).
- **`paal/tools/c`:**
  6. Keep volatility independent of `MemoryOrder.RELAXED` in `qbelower.py` so `volatile _Atomic` reads never fold away.
  7. Fix 64-bit signed `/` and `%` constant folding across `ir/passes/fold.py`, `constexpr.py`, and `ppexpr.py`.
  8. Mask input before shifting in `__builtin_bswap16`; fix `__builtin_frame_address(0)` to return a stable frame ref.
  9. Reject `__int128`/`__int128_t`/`__uint128_t` with `TypeCheckError` until 2-limb lowering exists; diagnose or
     edge-convert `long double` at Linux ABI boundaries.
- **Gate:** Turn all 20 checks from the correctness probe suite into permanent unit/E2E regression tests; 0 failures.

#### Slice 2 - Cheap Shared JIT + AOT Wins in `paal/qbe`

1. Break the amd64 `setcc %Rb; movzbl %Rb, %Rd` false dependency in `amd64/emit.py` (and `asmemit.py`).
2. Add GVN compare algebra (`ceq`/`cne`/`xor` with `util.cmpwlneg`, `ext(cmp)`, `ext(load)`, range collapse) in
   `gvn.py`.
3. Stop `ifopt._Ifconvert` from converting branch-only phis; emit `and`/`or` for boolean constant-arm selects.
4. Fix `emit.branch_targets` polarity (prefer higher `Blk.loop` target for conditional branch when neither is next).
5. Fix `gcm._sinkref` to sink only when the original instruction dies; add trivial-phi cleanup.
6. Add amd64 RMW folding (`mov; add/sub; mov` -> memory-dest op) for inline refcounts, plus a conservative walk budget
   in `load_opt` to cap $N(N-1)/2$ worst cases.

#### Slice 3 - High-ROI C Lowering & AOT Wins (`paal/tools/c` + minimal QBE ops)

1. Expand constant `<= 64B` `memcpy`/`memmove`/`memset` (honoring `-fno-builtin`), replace `ZeroMem > 64B`'s byte loop
   with `memset` (hosted) or an 8-byte word loop (freestanding), and cap `simpl._blit` expansion size.
2. Lower pointer subtraction (`b - a`) via shift + odd-inverse multiply (`exprs.py`), signed pow2 + 32-bit const div in
   `simpl.py`, and `2^k +/- 1` multiplies.
3. Wire `_Noreturn` / `__attribute__((cold))` -> `hlt` + `.cold`, look through `__builtin_expect` onto a softer
   `.unlikely` layout hint, and inline single-call-site `static` functions.
4. Rotate `while`/`for` loops in `stmts.py` (small guarded conditions).
5. Add `bswap` and `rotl`/`rotr` QBE ops (+ GVN rotate idiom recognition) and `cpu_caps`-gated `popcnt`.
6. Omit leaf frame pointers by default in `paal/tools/c` (unless `-g` or `-fno-omit-frame-pointer`).

#### Slice 4 - Deeper Mid-End, ABI, and Interpreter Dispatch Wins

1. Add `base + index * scale + offset` tracking in `qbe/alias.py`, enable `fill_loop` before repaired `load_opt`, add
   bounded block-local DSE, and (for AOT) run an optional second alias/load/GVN/GCM pass when productive.
2. Add compact known-bits and unsigned-interval fact propagation onto `_Gvn.zeroval` (benefiting JIT guards and C
   alike).
3. Scalarize `<= 8B` register-passable aggregates in the C frontend (and evaluate AOT post-`abi1` memory rerun for 16B).
4. Add a `coldmap`-style call-effects side table (`const`/`pure`/`malloc`) and C distinct-symbol option.
5. Inline tiny `ret` and `jmptab` targets at unconditional `jmp` sites during emission (fixing shared epilogues and
   per-handler computed-goto BTB dispatch; drop unreachable `jmptab` bounds checks).
6. Optional later additions: `umulh`/`smulh` (64-bit const div + real `__int128`), `tailcall` terminator (for
   `--with-tail-call-interp`), and post-RA copy forwarding.

---

## 5. Implementation Progress

### 5.1 Slice 1 - P0 Correctness Sweep (Completed, `816a7434`)

All 11 P0 correctness items across `paal/qbe`, `paal/asm`, and `paal/tools/c` have been implemented and verified with
permanent unit/E2E tests and 25/25 passing checks in the external probe regression suite:

- **`paal/qbe` and `paal/asm`:**
  - `rega.py`: Preserved dead-result `ldar*` / must-execute volatile loads instead of deleting them, allocating a
    scratch register when the result has no remaining uses.
  - `arm64/asmemit.py` and `arm64/emit.py`: Never allocate `wzr`/`xzr` as the destination of ARM64 LSE acquire RMWs
    (`ldaddal`/`ldsetal`/`ldclral`/`ldeorl`/`swpal`), preventing silent drop of acquire semantics.
  - `mem.py`: Stack promotion now checks the load result class when forwarding to `loadsw`/`loaduw` (preserving sign/
    zero extension and guarding float-to-int bitcasts).
  - `load.py`: Fixed `_load` to add `sl.off` onto rebuilt addresses when coalescing/hoisting across blocks (unblocking
    later loop-aware load hoisting).
  - `arm64/asmemit.py` and `paal/asm/objfmts/dwarf.py`: Emitted instruction-accurate per-SP-change CFA rows across
    ARM64 prologues and epilogues for async stack unwinding.
- **`paal/tools/c`:**
  - `backend/qbelower.py` and `ir/`: Kept volatility orthogonal to `MemoryOrder.RELAXED` so `volatile _Atomic` reads
    never fold away on ARM64 or amd64.
  - `ir/passes/fold.py`, `frontend/constexpr.py`, and `preprocess/native/ppexpr.py`: Fixed 64-bit signed `/` and `%`
    constant folding to use exact integer truncating division instead of IEEE 754 float division.
  - `frontend/lowering/builtins.py`: Masked input to 16 bits before shifting in `__builtin_bswap16`, and fixed
    `__builtin_frame_address(0)` to emit a stable frame address ref.
  - `types/`, `frontend/typeconv.py`, `frontend/typeresolve.py`, `frontend/lowering/exprs.py`: Added `IntRank.INT128`
    with accurate 16-byte layout/alignment while rejecting actual `__int128` value lowering fail-closed with
    `TypeCheckError` (keeping host CPython headers like `pycore_uop.h` parseable across all 18 `paal/_rt/*.c` files).
    Diagnosed unsupported `long double` Linux ABI boundary lowering and added pure constant-ternary folding in
    `exprs.py`/`constexpr.py` so dead `long double` arms in glibc `<math.h>` (`isinf`/`isnan`) do not trigger lowering.
- **Verification:** `ruff`, `flake8`, `paal.tools.precheck`, `mypy`, 25/25 `check_regressions.py`, 2,227 `pytest`
  tests, and compilation of all 18 `paal/_rt/*.c` files passed with 0 failures.

### 5.2 Slice 2 - Cheap Shared JIT + AOT Wins in `paal/qbe` (Completed, `d04d09c6`)

All 6 Slice 2 optimizations have been implemented in `paal/qbe` (with full text-vs-`AsmOut` parity and round-trippable
public QBE IL preserved):

1. **amd64 `setcc` false dependency (`amd64/emit.py`):** Changed `O.flag*` templates from `set{s} %B=\n\tmovzbl %B=,
   %W=` to `movl $0, %W=\n\tset{s} %B=` (automatically inherited by `amd64/asmemit.py` via `_OMAP_FORMATS`).
2. **GVN compare & load-extension algebra (`gvn.py`):** Added `_simplify_cmp_ext` in `_dedupins`:
   - `ceq{w,l} (int_cmp), 0` and `xor (int_cmp), 1` -> `cmpwlneg(int_cmp)` (integer compares only).
   - `cne{w,l} (cmp), 0` -> eliminate or widen to `l` (notably covering `O.cnel`, which has `hasid=0` in upstream
     `ops.h`, collapsing `unlikely(p == 0)` from 12 instructions down to 2).
   - `ext{s,u}{b,h,w} (cmp)` -> widen compare result class directly to `l`.
   - `ext* (load{s,u}{b,h,w})` -> widen load to `l` when safe (no `UPHI`/`coldmap` uses).
3. **If-conversion & range-check collapse (`ifopt.py`, `driver.py`):**
   - Refused branch-only single-use condition phis in `_Ifconvert._okjoin` whenever `thread_phi_branches` can thread
     them (`s1.phi is None and s2.phi is None`).
   - Added `_try_bool_phi` in `_Ifconvert._convert` to fold boolean constant-arm phis directly to `copy`, `and`/`or`,
     or unsigned range checks `(x - lo) <=u (hi - lo)` / `>u`, nopifying dead single-use compares and updating `t.def_`.
   - Added `fold_range_branches` (wired after `thread_phi_branches`) and up to 2 `ifconvert` + `simpl_cfg` iterations
     when `ifconvert` makes changes.
4. **Branch polarity (`emit.py`):** Updated `branch_targets` so that when neither successor is the fallthrough block
   `b.link`, the conditional branch targets the successor with higher `Blk.loop` (or the non-`.cold` successor on tie),
   moving the unconditional `jmp` onto the colder/exit edge.
5. **No live cloning in `gcm._sinkref` & trivial-phi cleanup (`gcm.py`, `gvn.py`):** Precomputed total vs sinkable
   uses in `gcm._sink` so non-compare ops only sink when the original instruction dies in `_dce_after_sink` (keeping
   compare sinking into `b.jmp.arg` enabled for `split_compare_branches`), eliminating duplicated loop adds in exit
   blocks (`mandel`, `remat`, `spill-lifetimes`, `rega1`). Added a post-RPO `_dedupphi` sweep and constant-`jnz` fold in
   `gvn.py`.
6. **amd64 RMW folding & `load_opt` walk cap (`ops.py`, `amd64/isel.py`, `amd64/emit.py`, `load.py`):**
   - Added 5 internal post-isel `PAAL_OPS` (`xaddm`, `xsubm`, `xandm`, `xorm`, `xxorm`) emitted as
     `add/sub/and/or/xor%k %0, %M1` (keeping `ops.OPS` and public text IL unchanged) and folded same-block
     `load + alu + store` (including RIP-relative globals and indexed addresses) into single memory-destination
     instructions.
   - Added `_MAX_DEF_STEPS = 256` in `load.py` to cap backward alias queries on straight-line store chains.

#### Slice 2 Measured Results (Linux `amd64`, Intel Xeon, best of 5)

| Microbenchmark / Metric | Before Slice 2 | After Slice 2 | Speedup / Delta | Reference (`gcc -O2`) |
| --- | ---: | ---: | ---: | ---: |
| `list_walk` (`unlikely(p->val == skip)` + `!(p->val & 1)`) | 111.0 ms | **40.3 ms** | **2.75x** | 38.7 ms |
| `byte_class_branch` (`'0'..'9' \|\| 'a'..'z'`) | 146.9 ms | **77.6 ms** | **1.89x** | 44.3 ms |
| `byte_class_val` (`c += (ch >= '0' && ch <= '9')`) | 77.6 ms | **48.9 ms** | **1.59x** | 47.3 ms |
| `refcount_loop` (`rc[0] += 1; rc[1] += 2`) | 35.4 ms | **23.7 ms** | **1.49x** | 0.0 ms (closed-form) |
| `load_opt` straight-line compile time (`N = 1024`) | 1,618.1 ms | **890.4 ms** | **1.82x** | - |
| JIT corpus `.text` size (`amd64`, 43 cases) | 726,185 B | **726,320 B** | **+135 B (+0.02%)** | - |
| JIT corpus `.text` size (`arm64`, 43 cases) | 719,396 B | **719,092 B** | **-304 B (-0.04%)** | - |

On the JIT corpus, RMW folding, compare algebra, and live-sinking fixes nearly paid for the +2 B per `movl $0` used to
break amd64 `setcc` false dependencies (+0.02% net on `amd64`), while shrinking `arm64` `.text` by 304 bytes. All QBE
golden snapshots (`paal/qbe/tests/golden/`, 209 files) were updated via `paal.qbe.tests.golden`.

- **Verification:** `ruff`, `flake8`, `paal.tools.precheck`, `mypy` (1,463 source files), 25/25 `check_regressions.py`,
  and 2,012 passed / 204 skipped / 0 failed across `paal/qbe/tests/` (including `test_targets.py`, `test_diff.py`, and
  `test_jitcases.py`), `paal/tools/c/tests/`, `x/llpy2/tests/`, and `paal/asm/**/tests/`.
- **Follow-up fix (`62441e02`):** Re-normalized and folded downstream ops (plus bounded local dead-pure cleanup) after
  post-RPO trivial-phi rewriting in `gvn.py`, fixing an HIR generator test (`imulq` with two constant operands after
  trivial-phi substitution) and `copy.py` pruned-block rescue invariants.

### 5.3 Slice 3 - High-ROI C Lowering & AOT Wins (Completed, `1a38864d`, `28f5da48`)

All agreed Slice 3 optimizations across `paal/asm`, `paal/targets.py`, `paal/qbe`, and `paal/tools/c` have been
implemented and verified. Per CPython's recent default convention, **leaf frame-pointer omission (item 6) was
intentionally skipped** (no default-omit switch was added; `CompileConfig.frame_pointer` remains `True`).

- **`paal/asm`, `paal/targets.py`, and `paal/qbe` (`1a38864d`):**
  1. **First-class bit ops (`bswap`, `popcnt`, `rotl`, `rotr`) & GVN rotate recognition:**
     - Added `bswapl`/`bswapq`, `rol`/`ror`, and `popcntw`/`l`/`q` encodings in `paal/asm/amd64/specs.py`, plus
       `DupRegField`, `rev`, `rev16`, `ror` (register `rorv` and immediate `extr` alias), and `extr` in
       `paal/asm/arm64/{fields,specs}.py` (22/22 `llvm-mc` differential sweep tests passing).
     - Added `CPU_CAP_AMD64_POPCNT` and host capability probing in `paal/targets.py` (keeping portable baseline
       `baseline_cpu_caps('amd64', ...) = 0`), plus `Target.popcnt: bool = False` in `paal/qbe/types.py`.
     - Added round-trippable public `PAAL_OPS` (`bswap`, `popcnt`, `rotl`, `rotr`) in `paal/qbe/ops.py` with constant
       folding (`fold.py`), amd64 (`bswap`/`rol`/`ror`, hw `popcnt` when `T.popcnt` else 12-op multiply-SWAR), and
       arm64 (`rev`/`ror`/`neg+ror`, 12-op SWAR) instruction selection and emission.
     - Added `_simplify_rotate` in `paal/qbe/gvn.py` recognizing `(x << c) |/^/+ (x >> (W - c))` and variable rotate
       idioms into `rotl`/`rotr` (gated off on base `rv64`), cutting `_chacha20.s` from 369 lines to 173 lines (-53%).
  2. **QBE `simpl.py` constant division, multiply, and capped `Blit` loop fallback:**
     - Lowered signed `div`/`rem` by powers of 2 (`KW`/`KL`), 32-bit `udiv`/`urem`/`sdiv`/`srem` by arbitrary constants
       via 64-bit magic multiply, and `mul` by `-1` (`neg`) or `2^k +/- 1` (`shl + add/sub`, preserving amd64's
       1-instruction `lea` for `3`/`5`/`9`).
     - Capped inline `Blit` expansion at `_MAX_INLINE_BLIT = 128` bytes; larger blits split into an 8-byte copy loop +
       4/2/1 tail (returning `cfg_changed = True` to `driver.py`), serving as a universal fallback for freestanding C
       and raw QBE IL while keeping hosted C free to call libc `memcpy`.
  3. **`.unlikely` branch hint (`driver.py`, `emit.py`, `ifopt.py`):**
     - Added `.unlikely` label hint alongside `.cold`: layout order `normal -> .unlikely -> .cold`, `branch_targets`
       polarity preference `normal > .unlikely > .cold`, and `ifconvert` veto, without applying `.cold`'s spill-weight
       penalty.
- **`paal/tools/c` (`28f5da48`):**
  1. **Clean config fields & `args.py` mappings:** Added `OptimizeConfig.{expand_libc_builtins, disabled_builtins,
     rotate_loops}` and `CompileConfig.{freestanding, target_cpu_caps}` (defaulting to portable baseline `0`), mapped
     cleanly in `args.py` from `-ffreestanding`/`-fhosted`, `-fno-builtin`/`-fbuiltin`/`-fno-builtin-<fn>`,
     `-mpopcnt`/`-mno-popcnt`, and `-march=native`. Zero-libc `CrtMode.BUILTIN_SYSCALL` builds automatically use
     freestanding lowering in `CompilerDriver.build_executable`.
  2. **Memory builtins, `ZeroMem`/`Blit` lowering, and bit ops (`builtins.py`, `qbelower.py`, `qbeimpl.py`, `ir/`):**
     - Expanded constant-size `memcpy` (`<= 64B`), `memmove` (`<= 32B`, load-all-then-store for exact overlap), `memset`
       (`<= 64B`, `ZeroMem` for 0 or byte-broadcast 8/4/2/1 stores), string-literal `strlen`, and `memcmp(..., N) == 0`
       / `!= 0` / `!memcmp(...)` (`N <= 16`, branchless XOR+OR) for both `__builtin_*` and plain libc spellings.
     - Replaced `ZeroMem > 64B`'s byte-by-byte loop with `call $memset` (hosted, guarding self-recursion inside
       `memset`) or an 8-byte `storel` loop + 4/2/1 tail (freestanding); lowered hosted `Blit > 128B` to `call $memcpy`
       (leaving freestanding/`<= 128B` to `il.Blit` and QBE's `simpl.py` cap).
     - Added `UnaryOpKind.BSWAP`/`POPCNT` (with constant folding in `fold.py`) and lowered `__builtin_bswap16/32/64`,
       inline asm `bswap`, and `__builtin_popcount/l/ll` directly to QBE `O.bswap`/`O.popcnt`.
  3. **Pointer subtraction (`exprs.py`):** Factored element stride `stride = 2^k * m` (`m` odd) and lowered `(p - q)` to
     arithmetic `SHR` by `k` + `MUL` by `pow(m, -1, 1 << 64)`, eliminating `idivq`/`sdiv` for non-power-of-two structs.
  4. **`_Noreturn`/`.cold`, `__builtin_expect` -> `.unlikely`, single-site `static` inlining, and loop rotation:**
     - Propagated `_Noreturn` / `__attribute__((noreturn))` / `__attribute__((cold))` (plus known libc noreturn callees
       when builtins are enabled) onto `SymbolEntry` and `IrFunction`; emitted `Unreachable()` (`hlt`/`ud2`) after
       noreturn calls (with safe terminated-arm handling in `_lower_ternary`) and tagged branches leading directly to
       cold/noreturn calls `.cold`.
     - Unwrapped `__builtin_expect` in `if`/`while`/`do-while`/`for` conditions (`stmts.py`) to tag unlikely arms
       `.unlikely` without widening conditions to `long`.
     - Extended `InlinePass` (`inline.py`) to reject `.cold` callees from heuristic inlining and inline single-call-site,
       non-address-taken `Linkage.INTERNAL` helpers up to 512 instructions (zero code-size growth once stripped).
     - Added `LoopRotatePass` (`ir/passes/rotate.py`), running after `LoopUnrollPass` at `-O1+` so `LoopUnrollPass`
       still sees canonical pre-tested loops while every remaining top-tested `while`/`for` loop rotates into a guarded
       bottom-tested loop (`sum_rotated` compiles to a 4-instruction, 1-branch loop on `amd64`).

#### Slice 3 Measured Results (Linux `amd64`, Intel Xeon, best of 5, `-O2` with `unroll=False`)

| Microbenchmark | Before Slice 3 (`62441e02`) | After Slice 3 (portable) | After Slice 3 (`-mpopcnt`) | Speedup vs Before | Reference (`gcc -O2`) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `ptr_diff_24` (`struct S24 *p - *q`) | 88.51 ms | **23.14 ms** | 23.20 ms | **3.82x** | 15.98 ms |
| `hash_mul33` (`h = h * 33 + buf[i]`) | 60.73 ms | **45.78 ms** | 45.65 ms | **1.33x** | 45.59 ms |
| `const_div_s32` (`i/10 + i%7 + i/8`) | 439.44 ms | **41.17 ms** | 41.13 ms | **10.67x** | 32.67 ms |
| `zeromem_4k` (`unsigned char buf[4096] = {0}`) | 209.72 ms | **6.70 ms** | 8.18 ms | **31.30x** | 10.02 ms |
| `small_memcpy_32` (`memcpy(dst, src, 32)`) | 49.78 ms | **22.87 ms** | 22.35 ms | **2.18x** | 14.93 ms |
| `bswap_rot_32` (`bswap32` + `(x<<7)\|(x>>25)`) | 106.16 ms | **29.65 ms** | 29.80 ms | **3.58x** | 29.87 ms |
| `popcount64` (`__builtin_popcountll`) | 43.42 ms | **42.90 ms** | **25.20 ms** | **1.01x / 1.72x** | 42.47 ms |
| `rotated_sum` (`for (i=0; i<n; i++) s += a[i]`) | 21.69 ms | **21.23 ms** | 21.88 ms | **1.02x** (1 branch/iter) | 22.07 ms |

- **Verification:** `ruff`, `flake8`, `paal.tools.precheck`, full-repo `mypy` (1,470 source files, 0 errors), 25/25
  `check_regressions.py`, 22/22 `llvm-mc` encoding sweeps, compilation of all 18 `paal/_rt/*.c` files (`verify_ir=True`,
  0 errors), and 2,037 passed / 204 skipped / 0 failed across `paal/tools/c/tests/`, `x/llpy2/tests/`,
  `paal/qbe/tests/`, `paal/asm/**/tests/`, and `paal/hir/vault/tests/test_portable_bundle.py`.

### 5.4 Slice 4A - GVN Known-Bits/Intervals & Emit-Time Tail Duplication (Completed, `057899fb`)

Implemented Slice 4 items 2 and 5 across `paal/qbe` and `paal/tools/c`:

1. **Compact known-bits & unsigned-interval facts in `paal/qbe/gvn.py`:**
   - Added a compact per-temp `_IntFact(z0, o1, umin, umax)` lattice propagated in RPO alongside `_dedupins`, with
     strict separation between context-insensitive `_def_facts` (safe under global GVN deduplication + GCM hoisting)
     and dominating branch-guard refinements (`_fact_jnzs`, filtered via `_branch_ranges`) used only to fold/kill ops
     in dominated blocks or fold `J.jnz` terminators.
   - Enforced strict QBE width semantics (`KW` facts never extrapolate to `KL` without `extuw`; `KL` facts truncate to
     low 32 bits for `KW` uses). Handles loads (`loadub`/`loaduh`/`loaduw`), compares, `ctz`/`clz`/`popcnt`,
     extensions, `and`/`or`/`xor`, `shl`/`shr`/`sar`, non-overflowing `add`/`sub`/`mul`, constant `udiv`/`urem`,
     acyclic merge phis, unsigned/non-negative signed branch guards, and bitmask guards `(x & M) == C` / `!= C`.
   - Eliminates redundant tag/bounds comparisons, redundant `ext*` ops, no-op/disjoint masks, `sar -> shr` on
     non-negative values, exact-constant expressions under equality guards, and provably-constant branches.
2. **Emit-time tail duplication of tiny `ret0` and `jmptab` blocks (`paal/qbe/emit.py`, `amd64/{emit,asmemit}.py`,
   `arm64/{emit,asmemit}.py`):**
   - Added shared `plan_tail_duplication` in `paal/qbe/emit.py` so text `emit.py` and binary `asmemit.py` stay 100%
     byte-identical on both `amd64` and `arm64` (preserving async `.eh_frame` CFI `remember_state`/`restore_state` and
     ARM64 `tbz`/`adr` range budgets).
   - At unconditional non-fallthrough jumps (`J.jmp` and conditional branch `other` edges) targeting eligible tiny
     `J.ret0` (`<= 3` ins, `<= 2` callee-saves, no `dynalloc`) or `J.jmptab` (`<= 8` ins, no `coldmap`/calls/atomics)
     blocks, emits the target body + `ret`/`jmpq *%reg`/`br x16` inline while sharing a single jump table per `jmptab`
     block and omitting now-unreachable original blocks.
3. **Unreachable `jmptab` bounds-check elision (`paal/tools/c/backend/qbelower.py`):**
   - Detected `Unreachable()` default targets (including jump-only chains such as `default: __builtin_unreachable();`
     and computed-goto `cg_undef_`) in `_lower_function` and elided the `ult` bounds check before `il.JmpTab` (also
     lowering dense unreachable-default switches starting at 4 cases). Combined with emit-time `jmptab` tail
     duplication, C computed-goto interpreters emit per-handler indirect jumps with zero bounds checks and a single
     shared jump table.

#### Slice 4A Measured Results (Linux `amd64`, Intel Xeon, best of 5, `-O2`, `unroll=False`)

| Microbenchmark / Metric | Before Slice 4A (`165ce296`) | After Slice 4A | Speedup / Delta | Reference (`gcc -O2`) |
| --- | ---: | ---: | ---: | ---: |
| `computed_goto_vm` (16-op threaded VM) | 98.06 ms | **57.50 ms** | **1.71x** | 41.62 ms |
| `switch_unreach` (`default: __builtin_unreachable()`) | 46.35 ms | **40.04 ms** | **1.16x** | 47.78 ms |
| `known_bits_guards` (tag masks + unsigned bounds) | 48.22 ms | **29.51 ms** | **1.63x** | 38.81 ms |
| `early_rets` (leaf shared-epilogue early returns) | 60.13 ms | **51.10 ms** | **1.18x** | 51.47 ms |
| JIT corpus changed cases (`amd64`, 6 cases) | 47,704 ins | **47,021 ins** | **-683 ins (-1.43%)** | - |
| JIT corpus changed cases (`arm64`, 13 cases) | 50,234 ins | **49,690 ins** | **-544 ins (-1.08%)** | - |

- **Verification:** `ruff`, `flake8`, `paal.tools.precheck`, full-repo `mypy` (1,498 source files, 0 errors), 25/25
  `check_regressions.py`, 37 golden snapshots updated via `paal.qbe.tests.golden`, and 2,024 passed / 204 skipped / 0
  failed across `paal/qbe/tests/` (including `test_asmemit.py`, `test_arm64_selection.py`, `test_jmptab.py`,
  `test_diff.py`, and `test_jitcases.py`), `paal/tools/c/tests/`, `x/llpy2/tests/`, and 6 HIR suites
  (`test_generators`, `test_direct_entries`, `test_inlined_loops`, `test_pure_calls_and_wrappers`,
  `test_containers_and_guards`, `test_portable_bundle`).

### 5.5 Remaining Slice 4 Backlog (Detailed Design Notes)

The remaining Slice 4 items were deferred to keep Slice 4A focused and cleanly isolated. Below is the detailed
engineering design, key invariants, trade-offs, and verification plan for each remaining cluster so any piece can be
picked up directly in priority order.

#### 5.5.1 Slice 4B - Memory, Index-Aware Aliasing, Loop Load Hoisting, DSE, and AOT 2nd Round

**Motivation:** Today `alias.py` only tracks `base + const_offset`, `load_opt` runs before `fill_loop` (so
`Blk.loop == 0` disables loop-invariant load hoisting) and before `gvn` (so `a[i]` computed twice or `o->n->key`
loaded across blocks never alias-match), and QBE performs no non-stack dead-store elimination.

1. **Index-aware aliasing (`paal/qbe/types.py`, `paal/qbe/alias.py`):**
   - Extend `Tmp` alias fields (and `_dataclasses.py` via `paal.utils.dataclasses.cli gen paal/qbe`) with an optional
     scaled index term: `alias_idx: int = 0` (temp id, `0` = none) and `alias_scale: int = 0` (signed byte stride,
     typically `1, 2, 4, 8, ...`).
   - In `fill_alias`:
     - Recognize `shl idx, k` (`scale = 1 << k`), `mul idx, c` (`scale = c`), and `add`/`sub` combining a base
       (`ALOC`/`AESC`/`ASYM`/`AUNK` with `alias_idx == 0`) with a scaled index (or combining an indexed pointer with a
       constant offset `ACON`, preserving `(base, idx, scale)` while updating `offset = wrap64(offset + c)`).
     - Also handle `add (base + (idx + c_i) * scale)` if `idx` is defined as `add idx0, c_i`: normalize into
       `base + idx0 * scale + (offset + c_i * scale)` so `a[i]` and `a[i + 1]` get the SAME `(base, idx0, scale)` with
       distinct offsets `0` and `scale`.
     - Preserve escape tracking conservatively: adding a non-constant index to an `ALOC` still marks the slot `AESC` if
       the derived pointer escapes, and `_store` on an indexed stack pointer must mark the whole slot mask dirty
       (`0xFFFFFFFFFFFFFFFF`) since the byte offset is dynamic.
   - In `alias(p, op, sp, q, sq, fn)`:
     - When `p` and `q` have the same provenance (`tp == tq`, `bp == bq`, and matching `sym` for `ASYM`):
       - If `(idx_p, scale_p) == (idx_q, scale_q)`: the dynamic term cancels identically; resolve `MUST_ALIAS` /
         `NO_ALIAS` purely from `delta = wrap64(offp + op - offq)` and `ovlap = -sp < delta < sq`. This immediately
         deduplicates `a[i]` loads and proves `a[i]` vs `a[i + 1]` non-aliasing.
       - If `(idx_p, scale_p) != (idx_q, scale_q)`: return `MAY_ALIAS` (do not assume no wraparound across distinct
         index terms).
     - In `load.py::_killbase` / `_rebase`: ensure `load_opt` treats an indexed pointer's `alias_idx` as a second base
       dependency when walking backward across phis (if `cur_b.phi` defines `alias_idx`, bail just as when `cur_b.phi`
       defines `alias_base`!).

2. **Enable `fill_loop` before `load_opt` (`paal/qbe/driver.py`, `paal/qbe/load.py`):**
   - Slice 1 already fixed the latent `_load` `+ sl.off` bug in `load.py:222`, and `load.py:591,719` already guards
     preheader load insertion on `bp.loop < cur_l.blk.loop`.
   - Calling `cfg.fill_loop(fn)` right before `load.load_opt(ctx, fn)` in `driver.py` activates loop-invariant load
     hoisting (recording `analyses.invalidate_cfg_order()` when `fill_loop` changes loop weights).
   - **Critical safety gate (JIT relaxed atomics):** Review A's MIR census found 3,707 `atomic='relaxed'` memory
     accesses in JIT-lowered code. Before enabling `fill_loop` ahead of `load_opt` globally for JIT, audit whether any
     relaxed MIR load relies on NOT being hoisted out of a spin/poll loop (e.g., flag polling without a fence or
     `ldar*`). Options: (a) enable globally and verify full HIR/concurrency/soak suites, or (b) gate behind
     `ctx.options['hoist_loop_loads']` (on for AOT, opt-in for JIT after audit).

3. **Bounded block-local backward DSE (`paal/qbe/load.py` or `paal/qbe/dse.py`):**
   - Run a single reverse scan per block right after `load_opt` (while `alias` info is already populated):
     - Maintain a small list/ring of active dominating-in-reverse stores `(addr_ref, sz)` (capped at e.g. 32 entries).
     - On a non-volatile `is_store(op)` at `addr` of size `sz`: if an active later store in the block `MUST_ALIAS`es
       with `delta == 0` and `later_sz >= sz` (or covers `[0, sz)` completely), `nopify(i)`. Otherwise append
       `(addr, sz)` (evicting oldest if over cap).
     - On any `is_load(op)` or `blit0`: drop active stores that `MAY_ALIAS` or `MUST_ALIAS` the read address.
     - On `O.call`, `O.fence`, `O.coldmap`, or any atomic/volatile op (`ldar*`, `stlr*`, `xchg*`, `xadd*`, `cmpxchg*`,
       `casb`): clear all active non-`ALOC` stores (and clear `ALOC` stores on `O.coldmap` or if escaped).
   - Strictly `O(B)` per block, safe for both JIT and AOT, and eliminates redundant sequential field/slot writes left
     behind after C-IR inlining and macro expansion.

4. **AOT-only optional 2nd `alias + load_opt + gvn + gcm` round (`paal/qbe/driver.py`,
   `paal/tools/c/backend/qbeimpl.py`):**
   - Because `load_opt` runs *before* `gvn`, loads whose addresses only become equivalent after `gvn` (e.g., `o->n->key`
     reloaded after common subexpression elimination, or loop-rotated `a[i]` addresses unified by `gvn`) are missed in
     round 1.
   - Gate behind `ctx.options['aot_second_mem_round']` (set in `QbeCodeGenerator.generate` when `optimize.level >= 2`
     and `not optimize.qbe_fast`; **off for JIT** so JIT compile times pay zero cost).
   - Trigger round 2 only when round 1's `gvn` or `gcm` actually modified the function (avoiding wasted passes on
     trivial functions): run `fill_alias` -> `load_opt` (and if `load_opt` changed anything: `dse`, `gvn_ex`,
     `simpl_cfg`, `gcm_ex`, respecting `analyses` invalidation and `ssacheck`).

#### 5.5.2 Slice 4C - Call-Effects Metadata (`const`/`pure`/`malloc`) & C Distinct-Symbol Aliasing

**Motivation:** Every call currently acts as a full memory barrier in `load_opt`, forcing reloads of loop-invariant
struct fields across read-only helpers (`strlen`, `memcmp`, `Py_TYPE`-like accessors) and preventing `alias.py` from
knowing that freshly allocated `malloc`/`calloc` pointers cannot alias pre-existing globals or arguments. Separately,
`alias.py:165` conservatively returns `MAY_ALIAS` for two distinct global symbols (`ASYM` vs `ASYM`), clobbering loads
across writes to unrelated C globals.

1. **C distinct-symbol aliasing (`paal/qbe/alias.py`, `paal/tools/c/backend/qbeimpl.py`):**
   - Add `ctx.options['distinct_syms']` (default `False` for raw QBE / JIT; set `True` by `QbeCodeGenerator` unless
     linker symbol aliasing is present).
   - In `alias.py:165`, when `tp == ASYM and tq == ASYM and not symeq(symp, symq)`: return `NO_ALIAS` instead of
     `MAY_ALIAS` when `distinct_syms` is enabled.
   - Note: `paal/tools/c` does not currently emit `__attribute__((alias(...)))` linker aliases; if alias attributes are
     ever added later, any aliased symbol pair must be excluded or `distinct_syms` disabled for that module.

2. **Call effects (`const` / `pure` / `malloc`):**
   - **Frontend extraction (`paal/tools/c/frontend/scopes.py`, `decls.py`, `ir/module.py`):**
     - Parse GNU attributes `const`/`__const__`, `pure`/`__pure__`, and `malloc`/`__malloc__` on function declarations
       and definitions into a compact `CallEffect` bitmask on `SymbolEntry` and `IrFunction` (plus known libc effects
       when `allows_libc_builtin(name)` is true: `strlen`/`memcmp`/`strcmp`/`strchr` as `PURE`; `malloc`/`calloc`/
       `aligned_alloc` as `MALLOC`; `abs`/`labs`/`llabs` as `CONST`).
   - **QBE representation (open decision to settle before implementing):**
     - *Option 1 (round-trippable QBE text syntax, matching the strict-superset rule):* Allow optional call-effect
       qualifiers in `paal/qbe/parse.py` / `il.py` / `dump.py` (e.g., `pure call $strlen(...)`, `const call $f(...)`,
       `malloc call $malloc(...)`), stored in `Ins` (or a side flag / `Fn.call_effects` map keyed by call ins). Fully
       round-trippable in `.ssa` dumps and testable in standalone `.ssa` unit tests.
     - *Option 2 (`ctx.options['call_effects']` side table, mirroring `coldmap` metadata):* Map symbol name -> effect
       bitmask via `Context.options`. Zero parser/IL changes, but `.ssa` dumps do not carry effects on standalone
       re-parse.
     - *Recommendation:* Option 1 (optional keyword prefix on `call`, parsed only when present) keeps QBE's text
       round-trip invariant 100% intact with ~25 lines in `parse.py`/`il.py`/`dump.py`.
   - **Backend consumers:**
     - `paal/qbe/load.py`: `CONST` and `PURE` calls do not kill memory slices in `_def`; `MALLOC` calls do not alias
       any pre-existing `ALOC`/`ASYM`/argument pointer (only memory derived from the `MALLOC` return itself).
     - `paal/qbe/alias.py`: Give a `MALLOC` call's result temp a fresh `ALOC`-like provenance (`AMAL` or `ALOC` with
       `alias_loc_sz = -1` and `alias_slot = tv`, tracked for escape via `_esc` just like stack allocations, but NOT
       eligible for `mem.promote`/`mem.coalesce`!). While unescaped, it proves `NO_ALIAS` against all globals, stack
       slots, and function parameters.
     - `paal/qbe/gvn.py`: `CONST` calls (with identical callee + argument refs, no varargs/aggregate args) can be
       inserted into `_gvntbl` and CSE'd (taking care not to CSE calls that could trap or diverge if hoisted above a
       guard - only deduplicate when dominated by the earlier call).

#### 5.5.3 Slice 4D - Small Aggregate Scalarization (`<= 8B` Frontend + Optional Post-`abi1` 16B Rerun)

**Motivation:** In `paal/tools/c`, every `struct`/`union` value - even 8-byte single-word structs like CPython's
`_PyStackRef` (`union { uintptr_t bits; }`) or `{ int a, b; }` - is lowered as a stack `Alloca` with `Blit` copies and
QBE aggregate types (`:T_...`). QBE's `abi1` runs *after* `mem.promote`/`load_opt`/`gvn`, so passing or returning
`{ int a, b; }` by value writes two 32-bit halves to a stack slot and reloads a 64-bit word (causing an x86-64
store-forwarding stall), and 16-byte register-passed structs (`{ ptr, len }`) round-trip stack slots across calls.

1. **Option A - Frontend/C-IR scalarization of `<= 8B` aggregates (`paal/tools/c/frontend/`):**
   - Identify "scalarizable" `RecordRefType`s (non-volatile, `size in (1, 2, 4, 8)`, natural alignment `<= size`,
     register-passable as a single integer or float register on the target SysV/AAPCS64 ABI - e.g. single-field float/
     double structs lower to `IR_F32`/`IR_F64`, integer/pointer/union structs `<= 8B` lower to `IR_U8`/`IR_U16`/
     `IR_U32`/`IR_U64`).
   - Careful ABI parity check: on `amd64_sysv`, `struct { float a, b; }` passes in `XMM0` (SSE class, NOT GPR!), while
     `struct { int a; float b; }` passes in `RAX` (INTEGER class) - and on `arm64`, `struct { float a, b; }` is an
     HFA passing in `s0, s1` (TWO float regs!). So **only** scalarize integer/pointer-only `<= 8B` records (and
     single-scalar `float`/`double` wrapper structs) into a single scalar ABI type, leaving mixed-float/HFA structs on
     the aggregate ABI path where QBE's `abi0`/`abi1` already matches SysV & AAPCS64!
   - For scalarized local variables whose address is never taken (or promoted in a small C-IR SROA pass before
     `qbelower.py`): keep the value in an SSA `Reg` (`IR_U64`/`IR_U32`) and lower field reads/writes (`s.a`, `s.b`) to
     shifts/masks (`(v >> off) & mask`, `(v & ~mask) | ((x & mask) << off)`). Eliminates both the stack slot AND the
     store-forwarding stall on `{ int a, b; }` with zero QBE backend changes and zero JIT compile-time cost.

2. **Option B - Optional AOT-only post-`abi1` memory cleanup (`paal/qbe/driver.py`, `alias.py`, `load.py`):**
   - Covers 16-byte two-register structs (`{ void *p; size_t n; }`) and non-scalarized aggregates across call
     boundaries without changing C-IR ABI types.
   - After `t_.abi1(ctx, fn)` in `driver.py` (gated on `ctx.options['aot_post_abi_mem']`, off for JIT), run a fast
     `mem.promote` + `ssa` + `alias.fill_alias` + `load.load_opt` + `mem.coalesce` pass.
   - Requires teaching `alias.py` (and `load.py`) to handle physical registers (`is_reg(r)`, `ref_val(r) < TMP0`)
     introduced by `abi1` for register-passed parameters/returns without tripping `check(ref_val(r) >= TMP0)` or
     incorrectly aliasing physical regs across calls.

#### 5.5.4 Slice 4E - Optional Codegen & ABI Extensions

1. **64-bit high-multiply ops (`umulh` / `smulh`):**
   - Add round-trippable `O.umulh` / `O.smulh` (`PAAL_OPS`) in `paal/qbe/ops.py` + `fold.py`, lowered to `mulq`/`imulq`
     (1-operand form reading `%rax`, producing high 64 bits in `%rdx`) on `amd64` and `umulh`/`smulh` on `arm64`.
   - Unlocks 64-bit constant division/remainder via magic multiply in `paal/qbe/simpl.py` (eliminating `idivq`/`divq`
     for arbitrary 64-bit constants in AOT C; JIT currently has 0 integer divides) and provides the backend primitive
     needed if real 2-limb `__int128` multiplication is ever implemented in `paal/tools/c`.

2. **Guaranteed tail-call terminator (`tailcall`):**
   - Add a round-trippable `tailcall` / `J.tailcall` terminator in `paal/qbe` (and `musttail` / sibling-call lowering in
     `paal/tools/c` for `__attribute__((musttail))` and CPython's `--with-tail-call-interp`).
   - Requires matching stack-argument area (no outgoing stack args larger than incoming frame, or frame-reuse copying),
     restoring callee-saved regs + tearing down the frame before `jmp sym` / `b sym` (or `jmpq *%reg` / `br x16`), and
     text-vs-`AsmOut` parity on amd64 + arm64.

3. **Post-RA copy forwarding & dead-copy cleanup (`paal/qbe/rega.py`):**
   - After `rega.py` lowers parallel phi moves (`pmgen`), a quick per-block forward copy-propagation + backward dead
     register-move sweep cleans up redundant `mov %r1, %r2; op %r2, %r3` chains and dead exit moves without changing
     the register allocator's core algorithm. Must preserve live-out regs at block terminators (`J.ret0`, `O.coldmap`,
     call argument regs).

4. **ARM64 NEON hardware `cnt` for `O.popcnt` & optional MIR `popcnt`:**
   - `O.popcnt` already exists in QBE (`1a38864d`) with hardware `popcntl`/`popcntq` on amd64 (when
     `CPU_CAP_AMD64_POPCNT` is set) and a 12-op multiply-SWAR fallback on portable amd64 and ARM64.
   - On ARM64 (where Advanced SIMD `cnt` is mandatory in ARMv8-A, no feature flag needed!), `O.popcnt` can be lowered
     to a 4-instruction sequence (`fmov d31, x0` -> `cnt v31.8b, v31.8b` -> `addv b31, v31.8b` -> `umov w0, v31.b[0]`,
     masking to 32 bits for `KW`), requiring only those 4 SIMD encodings in `paal/asm/arm64/specs.py` + `llvm-mc` sweep
     entries.
   - Exposing `popcnt` (alongside `ctz`/`clz`/`bswap`) in `paal/mir` is a small additive change if JIT codegen ever
     needs `int.bit_count()` intrinsics.

---

### 5.6 CPython 3.15.3 Re-Profile, `jmptab`-Scoped GVN, and Inliner Tuning

Re-compiling and profiling CPython 3.15.3 (GIL & `--disable-gil` FT) after Slices 1–4A exposed a major interpreter-loop
bottleneck alongside two small C-IR inliner issues and a `long double` literal edge case in `math`/`cmath`:

1. **`jmptab`-scoped GVN + `max_jmptab_ins = 12` (`paal/qbe/opt/gvn/engine.py`, `paal/qbe/emit/text.py`):**
   - Disassembling `_PyEval_EvalFrameDefault` post-Slice-4A revealed that its single shared dispatch block still ran
     **190 insns / 68 `(%rbp)` stack stores** (GIL) and **205 insns / 73 `(%rbp)` stack stores** (FT) unconditionally
     on every bytecode before `jmp *`, blocking Slice 4A's emit-time `jmptab` tail-duplication (1 shared `jmp *` vs
     GCC's ~260 per-opcode indirect jumps).
   - **Root cause:** QBE's flat RPO GVN table (`_gvntbl`, inherited from upstream `qbe/gvn.c`) deduplicated pure
     `oparg`/`stack_pointer`/`next_instr` expressions across mutually exclusive sibling `case` arms of the 257-way
     `switch (opcode)` (`J.jmptab`), causing GCM to hoist ~60 speculative expressions into the dominating dispatch block.
   - **Why `jmptab`-scoped rather than blanket dominator-only GVN:** Testing strict dominator-only GVN across all 13
     JIT golden cases showed that `paal`'s JIT heavily relies on 2-way `J.jnz` diamond CSE (e.g. 1,413 non-dominating
     `jnz` hits in `opt_HttpHeaders_unpack`) to collapse merge `phi`s (`+599 insns / +324 spills` without it). Scoping
     the guard strictly to `J.jmptab` switch-arm scopes (`e_sc == b_scope or dom(e, b)`, with zero overhead when a
     function contains no `jmptab`) preserved **100% byte-identical JIT & upstream golden outputs (0 golden diffs)**
     while collapsing `_PyEval_EvalFrameDefault`'s dispatch block from 190–205 insns down to 5–10 insns.
   - Raising `plan_tail_duplication`'s `max_jmptab_ins` from `8` to `12` enabled emit-time tail-duplication on BOTH
     builds: GIL `_PyEval_EvalFrameDefault` jumped from **1 -> 258** per-opcode `jmp *` dispatch tails, and FT jumped
     from **1 -> 260** (matching `gcc -O3`'s `260` / `262` computed-goto dispatch sites without enabling C computed
     gotos!).

2. **`InlinePass` cold-error helper guard & single-site loop-pressure guard (`paal/tools/c/ir/passes/inline.py`):**
   - Kept call-dense / error-sentinel non-`inline` helpers (like `_json.c`'s `raise_errmsg`, previously cloned 7x into
     `scanstring_unicode`) and multi-block `.unlikely` call sites out-of-line: `scanstring_unicode` shrank `1,074 -> 848`
     insns (`42 -> 26` calls), while allowing non-loop dispatchers (`scan_once_unicode`) a larger single-site budget
     (`768` insts, `568 -> 1,274` insns).
   - Prevented single-site inlining from merging loop-containing callees (`binarysort`, `count_run`, `found_new_run`,
     `merge_init`) into already-large looped callers (`list_sort_impl` with `>= 32` blocks): `list_sort_impl` returned
     from `1,300 insns / 311 rbp` to **`631 insns / 112 rbp`**.

3. **Compile-time `long double` literal conversion (`paal/tools/c/frontend/lowering/exprs.py`):**
   - Lowered compile-time `long double` literals explicitly cast or implicitly passed to `float`/`double` (such as
     CPython's `Py_MATH_TAU = 6.2831...L` passed to `PyFloat_FromDouble(double)`) directly to `IR_F32`/`IR_F64` without
     weakening the Slice 1 fail-closed 16-byte `long double` runtime ABI check. All **22/22** shared extension modules
     (including `math` and `cmath`) now build cleanly on Linux `amd64` for both GIL and FT.

#### CPython 3.15.3 / 3.15.3t Results (live 3-way vs `GCC 13.3.0 -O3` with computed gotos)

- **Build:** 204/204 GIL core TUs (`138.3s`, `6.29 MB`), 204/204 FT core TUs (`151.0s`, `7.04 MB`), 22/22 sharedmods
  each (`math` & `cmath` passing).
- **Full 9-benchmark suite (median of 5; cold startup median of 9):**

| Benchmark | `gcc -O3` GIL | R2 GIL | **Now GIL** | Ratio (R0 -> R2 -> **Now**) | `gcc -O3` FT | R2 FT | **Now FT** | Ratio (R0 -> R2 -> **Now**) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `startup` | 14.31 ms | 14.73 ms | **13.61 ms** | 1.25x -> 1.03x -> **0.95x** | 16.81 ms | 18.69 ms | **16.49 ms** | 1.57x -> 1.11x -> **0.98x** |
| `str_ops` | 79.16 ms | 90.65 ms | **86.98 ms** | 1.52x -> 1.15x -> **1.10x** | 93.01 ms | 99.97 ms | **88.70 ms** | 1.81x -> 1.07x -> **0.95x** |
| `json_rt` | 41.74 ms | 52.72 ms | **48.04 ms** | 1.64x -> 1.26x -> **1.15x** | 47.00 ms | 59.39 ms | **52.65 ms** | 1.89x -> 1.26x -> **1.12x** |
| `dict_120k` | 106.72 ms | 152.05 ms | **101.74 ms** | 1.88x -> 1.42x -> **0.95x** | 131.46 ms | 199.10 ms | **128.99 ms** | 1.99x -> 1.51x -> **0.98x** |
| `sort_120k` | 35.94 ms | 58.32 ms | **42.11 ms** | 2.00x -> 1.62x -> **1.17x** | 42.31 ms | 66.86 ms | **46.93 ms** | 2.12x -> 1.58x -> **1.11x** |
| `int_loop` | 279.60 ms | 553.70 ms | **308.04 ms** | 2.95x -> 1.98x -> **1.10x** | 306.90 ms | 669.66 ms | **411.21 ms** | 3.19x -> 2.18x -> **1.34x** |
| `oop_alloc` | 47.93 ms | 145.09 ms | **57.34 ms** | 4.73x -> 3.03x -> **1.20x** | 56.33 ms | 190.59 ms | **69.59 ms** | 4.83x -> 3.38x -> **1.24x** |
| `nbody` | 22.22 ms | 84.24 ms | **28.61 ms** | 5.62x -> 3.79x -> **1.29x** | 32.14 ms | 113.03 ms | **39.89 ms** | 4.68x -> 3.52x -> **1.24x** |
| `fib(28)` | 48.23 ms | 282.71 ms | **89.67 ms** | 8.35x -> 5.86x -> **1.86x** | 57.37 ms | 360.44 ms | **95.49 ms** | 7.47x -> 6.28x -> **1.66x** |
| **Geomean (excl. startup)** | **1.00x** | *2.14x* | - | **2.97x -> 2.14x -> 1.21x** | **1.00x** | *2.19x* | - | **3.07x -> 2.19x -> 1.19x** |

- **4-thread FT scaling (`4 x 400k int_loop`):** `354.7 ms -> 94.1 ms` (**3.77x scaling**, **1.11x** vs `gcc -O3`'s
  `84.4 ms`, down from R2's `180.7 ms`).
- **Pure-C 10-bench geomean:** **1.13x** (GIL) / **1.09x** (FT), with mixed Python+C `py_slot_init` dropping to
  **1.06x** GIL / **1.18x** FT and `py_slot_step` dropping from `4.03x -> 1.52x` GIL and `3.73x -> 1.33x` FT.
- **Verification:** `ruff`, `flake8`, `precheck`, `mypy` (0 errors); **1,932 / 1,932** `paal/qbe/tests` +
  `paal/tools/c/tests` passing with **0 golden snapshot diffs**.
