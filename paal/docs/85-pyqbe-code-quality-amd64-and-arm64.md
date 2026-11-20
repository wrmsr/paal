# 85 - pyqbe code quality for amd64 and arm64

2026-11-20. A backend-only pass over `paal/pyqbe` (plus standard encodings in `paal/pyasm`) to improve generated machine
code on both `amd64` and `arm64`, without changing a line of `paal/hir`, `paal/baseline`, `paal/mir`, or `paal/_rt`.
Everything begins from base `abbfab6` and ends at `53ad382` (code + goldens).

All measurements below were taken on an idle Linux x86_64 host (AMD Zen 2 Threadripper 3960X) using the workspace
interpreter: **CPython 3.14.10t** (`--enable-shared --disable-gil`, built with plain `-O3` — **neither PGO nor LTO**;
as noted in docs/68, a plain `-O3` `ceval` flatters JIT-to-interpreter ratios, so comparisons between JIT variants are
reported directly against base `abbfab6`). ARM64 correctness was verified with `llvm-mc`, `aarch64-linux-gnu-as`,
`clang --target=aarch64-linux-gnu -fuse-ld=lld`, and `qemu-aarch64`.

## The short version

1. **ARM64 code size and instruction count dropped sharply** (section 2, 4). Across the 11 optimizing-tier HIR jitcases
   (`textonly=True`), arm64 machine code fell from **348,700 B to 290,072 B (-16.8%)**, and `disasm` 4-byte slots
   (including literal-pool `.quad` data) fell from **87,175 to 72,518 (-16.8%)**. Across all four real HIR programs
   (`x/hirarch.py`), arm64 moved from **1.08x–1.11x** amd64's instruction count (with 13.6%–14.9% `movz`/`movk`/`movn`)
   down to **0.91x–0.93x** amd64's instruction count (**0.79x–0.81x** amd64's bytes, with `0.3%–0.4%` `movz`/`movk`/`movn`).
2. **AMD64 code size, executed instructions, and cache lines dropped across every real workload** (section 4). Across
   the 11 `opt_` jitcases (`textonly=True`), amd64 fell from **367,321 B to 342,202 B (-6.8%)**. On the four real HIR
   programs (`x/hirvary.py --foot`), executed generated instructions fell **2.5%–5.2%** and distinct 64-byte generated
   cache lines fell **4.3%–6.3%**. Wall-clock medians on idle Zen 2 improved or held flat across all four programs:
   `http_ping` **0.992x** (12 repeats), `marshal` **0.984x**, `sql_render` **0.992x**, `json_stream` **1.002x**.
3. **AMD64 per-function literal pooling was reverted after real idle-machine A/B** (section 1). It shrank `http_ping`
   I-cache lines by 5%, yet regressed Zen 2 wall time by **+1.7%** (`pool_cc`) and **+2.5%** (`pool_all`) because
   scattered RIP-relative loads from the tails of 350 active `.text` pages polluted L1D and L1 D-TLB and added
   load-to-branch latency on `callq *(.rip)`. Fixing `x/hirvary.py` to pass `cwd=tree` for `@TREE;` variants (so
   `python -m paal.mir.worker` subprocesses actually import the variant tree instead of `/work/git`) uncovered this.
   ARM64 literal pooling (`80a06a3`) was kept — on arm64 a 64-bit immediate costs 3–4 serial `movz`/`movk` instructions
   instead of a single `ldr Xt, .LlitN`.
4. **Two real compiler bugs caught and fixed** (section 2):
   - `remat.py` previously split `O.sel0` + `O.sel1+` select groups when rematerializing constants used by `sel1`,
     causing `_selsel` check failures in `fuzz.py` (`3bbfbdc`).
   - `copy.py::_dwl` left `p.visit = w` set on phi nodes after a failed recursion branch (inherited from upstream QBE's
     `copy.c` and exposed once `fca5655` enabled `KL` temps in `_dwl`), causing sibling branches of `or`/`and` asking
     for a wider `w` to falsely return `True`; `_dwl` also accepted shift counts `v == bits` instead of `v < bits`. Caught
     by real `qemu-aarch64` fuzzing on seed 11 and fixed in `05e27d5`.
5. **Compile time** (`paal.tools.bench_pyqbe --one-process --repeat 2`): `13.390 s -> 14.612 s` (+9.1%) on amd64 and
   `14.555 s -> 16.441 s` (+12.9%) on arm64 across 43 cases (189,867 IL lines), in exchange for the extra stack-coloring,
   cold-spill sinking, `stp`/`ldp` pairing, and ISel passes.
6. **Full validation passed with zero failures** from a detached snapshot of `53ad382` (section 5): `mypy paal`,
   `ruff check paal`, whole-tree `pytest paal` (3,600 passed), `paal/hir/tests --hir-refs 8` (365 passed),
   `paal/tests --engine hir` (400 passed), both 110-module full CPython stdlib soaks (`--engine hir --full` and built-in
   `--full`: 0 differing), 56/56 ARM64 QEMU corpus tests in both `textonly=False` and `textonly=True` (with linked
   `emit.py == asmemit.py` byte identity), all 6 `test_arm64_selection` QEMU suites, and 100/100 ARM64 QEMU fuzz seeds.

## 1. Phase A: fixing `hirvary` isolation and resolving AMD64 literal pooling

`x/hirvary.py` sets `PYTHONPATH=tree` for `@TREE;` variants, but `paal.mir.textstage.WorkerTextStage` spawns worker
subprocesses via `python -m paal.mir.worker`. Python `-m` prepends `cwd` to `sys.path[0]` ahead of `PYTHONPATH`, so
every `@TREE;` variant was silently compiling with `/work/git` instead of `tree`. Passing `cwd=tree` in
`x/hirvary.py` (`2ac082a`) restored true isolation (verified by differing `--foot` columns).

With isolation fixed, an idle-machine 6-repeat A/B compared `base` (`abbfab6`), `nopool` (all non-pool commits),
`pool_cc` (`6348b0d`: pooling 64-bit `call`/`cmp` immediates), and `pool_all` (also pooling `movabsq`):

```text
./python x/hirvary.py http_ping,marshal,json_stream,sql_render --foot --jobs 6 --repeat 6 ...
```

| program | `base` (`abbfab6`) | `nopool` | `pool_cc` | `pool_all` |
| --- | ---: | ---: | ---: | ---: |
| `http_ping` | 8.514 ms (1.000x) | **8.495 ms (0.998x)** | 8.637 ms (1.014x) | 8.705 ms (1.022x) |
| `marshal` | 5.167 ms (1.000x) | 5.135 ms (0.994x) | 5.116 ms (0.990x) | 5.154 ms (0.998x) |
| `json_stream` | 8.077 ms (1.000x) | 8.031 ms (0.994x) | 8.004 ms (0.991x) | 8.035 ms (0.995x) |
| `sql_render` | 5.927 ms (1.000x) | 5.937 ms (1.002x) | 5.925 ms (1.000x) | 5.927 ms (1.000x) |

On `http_ping`, `pool_cc` cut generated instructions (`189,712 -> 181,975`) and cache lines (`7,331 -> 6,975`) yet ran
**1.7% slower** than `nopool` (`pool_all` **2.5% slower**). Commit `2ac082a` removed the amd64 per-function literal
pool while keeping `pyasm/amd64` RIP-relative local `Label` patching (fixing `pyasm/amd64/printing.py` for `Label`
displacements) and adding dedicated tests for both `pyasm/amd64` RIP-label patching and `pyqbe/arm64` literal pooling.

## 2. Commits landed (`abbfab6..53ad382`)

Earlier commits in the same optimization sequence (`abbfab6..6348b0d`):

- `d55aae3` `pyqbe/stack`: exact live-range interference graph coloring and frequency-ordered spill slot placement.
- `fca5655` `pyqbe`: middle-end DCE after GCM sinking, algebraic identities (`x-x`, `x^x`, `x*0`, `x&0`), width analysis,
  power-of-two multiply strength reduction, and post-RA unconditional jump chain merging (`simpl_jmp`).
- `42f78a9` `pyqbe`: cold-aware spill cost weighting, safe copy/2-address hinting in `rega`, `.cold` edge blocks, and
  RISC swap-cycle scratch handling.
- `9feaa40` `pyqbe/amd64`: `testb`/`test` zero-checks, flag-dead `xorl` zeroing, 3-address `sub reg, imm` via `lea`,
  `movzbl`, and `KL and` + `KW` zero-test fusion.
- `ea49b7b` `pyqbe/arm64`: fast-local `SLOT` addressing, paired callee-save `stp`/`ldp`, leaf frame-pointer omission,
  `xzr` stores / `fmov` `+0.0`, and optimal `movz`/`movn` constant sequences.
- `16d69e7` `pyasm/arm64`: `tbz`/`tbnz`, PC-relative `ldr` literal, and FP `stp`/`ldp` encodings with full disasm/text
  support.
- `4090bc2` `pyqbe/arm64`: `tbz`/`tbnz` bit and sign-bit branches, `tst` fusion, and FP callee-save `stp`/`ldp`.
- `80a06a3` `pyqbe/arm64`: per-function PC-relative 64-bit literal pool in `textonly` mode (guarded against +-1 MiB
  `ldr` range).
- `6348b0d` `pyqbe/amd64` + `pyasm/amd64`: RIP-relative local label patching + per-function literal pool (amd64 pool
  later reverted in `2ac082a`; `pyasm/amd64` RIP-label patching retained).

Commits added in this completion pass (`2ac082a..53ad382`):

- `2ac082a` `pyqbe/amd64`: dropped amd64 per-function literal pool after Zen 2 A/B; fixed `x/hirvary.py` `cwd=tree`
  isolation; fixed `pyasm/amd64/printing.py` `Label` formatting; added RIP-label and arm64 pool tests.
- `3bbfbdc` `pyqbe`:
  - `spill.py` + `rega.py` + `driver.py`: **cold-only spill-store sinking** (`sink_cold_spills`) sinks hot spill stores
    whose slot is read only in `.cold` blocks/edges and whose temp remains live in a register at every hot->cold edge;
    `rega.py` emits sunk stores at the head of `.cold` edge blocks before `_pmgen`. On `http_ping`, this cut generated
    instructions by 3,470 (-1.83%) and generated cache lines by 112.
  - `rega.py`: Step 3 move hoisting ignores `.cold` predecessors when target `s` is hot.
  - `remat.py`: kept `O.sel0` + `O.sel1+` in one contiguous group (fixing the amd64 `_selsel` fuzz crash); skipped
    rematerializing inside deeper call-free inner loops (`b.loop > def_loop` when the loop has no calls).
  - `ifopt.py`: skipped `.cold` arms in `_okgraph` so cold paths are never speculatively executed.
- `6993f4b` `pyqbe/arm64`: **post-RA `stp`/`ldp` pairing** (`arm64/pair.py`, wired identically into `arm64/emit.py` and
  `arm64/asmemit.py`) pairs 64-bit GPR (`KL`, including `xzr` zero stores) and FPR (`KD`) loads/stores targeting
  adjacent 8-byte offsets within `[-512, 504]`, including a 6-instruction dependency-checked window for store-sinking
  and load-hoisting across pure register ops (including `O.addr`) and disjoint `RSLOT` accesses. Enforces ARM64 `ldp`
  `Rt != Rt2`, `c1.reg != base`, and non-`SP` data-register rules. Cut `opt_` arm64 textonly code by 6,304 B (-2.13%;
  683 `stp` + 988 `ldp` pairs).
- `05e27d5` `pyqbe/copy`: fixed `_dwl` `p.visit` sibling-poisoning (restoring `p.visit` on exit so failed phi queries
  never poison sibling `or`/`and` branches) and changed shift-width guard from `0 < v <= bits` to `0 < v < bits`.
  Added regression test in `test_gvn.py`.
- `ba70545` `pyqbe/arm64` + `pyasm/arm64`:
  - Enabled **ARM64 `csel` if-conversion** (`cansel=True` in `arm64/targ.py`), emitting `cmp`/`cmn`/`fcmpe`/`tst`
    immediately adjacent to `csel` with zero-operand `wzr`/`xzr` support in both `%0` and `%1`.
  - Added `mvn` (64-bit and 32-bit `orn Rd, zr, Rm`) and 19 unscaled signed-9-bit `ldur`/`stur` specs (extending
    `MemSImm9Field` to accept `Arm64MemOffset`) to `paal/pyasm/arm64`, all verified against `llvm-mc`,
    `aarch64-linux-gnu-as`, and `pyasm.disasm`.
  - Lowered `xor x, -1` to `mvn`, and folded `sub base, con` plus negative/unaligned offsets in `[-256, 255]` in
    `arm64/isel.py:_seladdr` into `ldur`/`stur`.
- `e542281` `pyqbe/amd64` + `simpl.py`:
  - Extended `amd64/isel.py:_anumber` to feed `O.shl` by `1/2/3` (as SIB scale `2/4/8`) and `O.sub(base, con)` (as
    negative displacement) into the existing mgen matchers, allowing `simpl.py` to strength-reduce `mul` by `2/4/8` to
    `shl` on amd64 too.
  - Lowered FP `+0.0` (exact zero bits, preserving `-0.0`) to `xorps`/`xorpd %xmm, %xmm` (zero `.rodata` load, zero
    relocations in `textonly=True`).
  - Added flag- and bit-identical `andq $imm31, %reg -> andl $imm31, %reg32` narrowing and flag-dead 3-address
    `shl $1/$2/$3` -> `lea` in `amd64/lea.py`.
  - Applied `_find_and_test` (`and` + zero compare -> `test`) in `amd64/isel.py:_selsel` as well as `_seljmp`.
- `53ad382` `pyqbe/tests`: regenerated 137 golden snapshots (net -1,038 assembly lines across the golden suite).

## 3. Ideas ablated and rejected

Every candidate below was prototyped and measured on the 11 `opt_` jitcases (and/or `http_ping`) before being dropped:

| idea | measured effect | why dropped |
| --- | --- | --- |
| AMD64 per-function literal pool (`6348b0d`) | `http_ping` **+1.7% / +2.5% slower** on Zen 2 | `.text` RIP loads polluted L1D + L1 D-TLB and added latency on `callq *(.rip)` |
| `cfg.fill_loop` before `load.load_opt` | `0 B` diff on all 11 `opt_` jitcases (both arches) | No loop-invariant load hoisting fired on HIR IR |
| Scratch-first reg order (`R10`/`R11` before `RAX..RDI`) | amd64 **+14,947 B**, arm64 **+616 B** | `R8..R15` add 1-byte REX prefixes on 32-bit ops and hurt arg/return coalescing |
| Spiller Belady / local next-use scoring | `0 B` (`belady`) to `-155 B` (-0.04%, `belady_strong`) | 86% of evictions are at call boundaries, not intra-block pressure |
| Flipped `_carve` (`(-b.loop, b.id)`) | Hot insns grew `33,285 -> 34,523` (amd64), `32,129 -> 32,636` (arm64) | Disturbed forward seeding into loop bodies |
| Post-RA greedy hot block layout | amd64 **+198 B** (`1,656 -> 1,631` hot jumps) | Breaking RPO widened short `rel8` branches; RPO over `[hot] + [.cold]` was already within 1.5% |

## 4. Final measurements (`abbfab6` vs `53ad382`)

### Real HIR workloads (`x/hirvary.py --foot`, idle Zen 2, plain `-O3` CPython 3.14.10t)

Command:

```text
./python x/hirvary.py http_ping,marshal,json_stream,sql_render --foot --jobs 6 --repeat 6 \
    "base=@/tmp/paal-work/base;" "final=@/tmp/paal-work/final;"
```

| program | variant | median ms | ratio | least ms | gen insns | gen 64B lines | entered KB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `http_ping` (6 rep) | base | 8.535 | 1.000x | 8.493 | 192,721 | 7,701 | 1,786 |
| `http_ping` (6 rep) | final | 8.699 | 1.019x | 8.435 | **186,647 (-3.2%)** | **7,240 (-6.0%)** | **1,716** |
| `http_ping` (12 rep)* | base | 8.586 | 1.000x | 8.389 | — | — | — |
| `http_ping` (12 rep)* | final | **8.520** | **0.992x** | **8.246** | — | — | — |
| `marshal` | base | 5.164 | 1.000x | 5.097 | 99,667 | 1,399 | 320 |
| `marshal` | final | **5.083** | **0.984x** | **5.080** | **94,462 (-5.2%)** | **1,311 (-6.3%)** | **307** |
| `json_stream` | base | 8.076 | 1.000x | 7.981 | 3,160,147 | 2,681 | 484 |
| `json_stream` | final | 8.094 | 1.002x | 8.002 | **3,073,026 (-2.8%)** | **2,514 (-6.2%)** | **467** |
| `sql_render` | base | 5.921 | 1.000x | 5.897 | 229,876 | 2,629 | 348 |
| `sql_render` | final | **5.870** | **0.992x** | **5.783** | **224,086 (-2.5%)** | **2,517 (-4.3%)** | **340** |

\* The 6-repeat `http_ping` run showed bimodal process-to-process spread on `final` (`8.435, 8.499, 8.639, 8.759, 8.785,
8.786`). A dedicated 12-repeat idle check (`./python x/hirvary.py http_ping --jobs 6 --repeat 12` across `base`,
`2ac082a`, `3bbfbdc`, `final`) settled cleanly at `base 8.586 ms` vs `nopool 8.516 ms (0.992x)`, `b1 8.521 ms (0.992x)`,
and `final 8.520 ms (0.992x)`.

### Cross-arch static code size (`x/hirarch.py` and `opt_*.ssa.xz`)

Command: `./python x/hirarch.py <prog> 0` on `base` (`abbfab6`) and `final` (`53ad382`):

| program | base arm64/amd64 insns | final arm64/amd64 insns | base arm64/amd64 bytes | final arm64/amd64 bytes | base arm64 `movz/k/n` | final arm64 `movz/k/n` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `http_ping` | 1.11x | **0.93x** | 0.90x | **0.80x** | 14.4% | **0.4%** |
| `marshal` | 1.09x | **0.91x** | 0.90x | **0.79x** | 14.0% | **0.4%** |
| `json_stream` | 1.11x | **0.93x** | 0.92x | **0.81x** | 14.9% | **0.3%** |
| `sql_render` | 1.08x | **0.91x** | 0.90x | **0.81x** | 13.6% | **0.4%** |

(Note: `hirarch.py` disassembles the trailing 8-byte literal-pool `.quad` entries as two `?` 4-byte slots, accounting
for 3.2%–4.3% of the arm64 count above; actual executed arm64 instruction count is ~0.89x amd64.)

Exact same 11 optimizing-tier HIR jitcases (`paal/pyqbe/tests/jitcases/opt_*.ssa.xz`, `textonly=True`):

| arch | `base` (`abbfab6`) | `final` (`53ad382`) | delta |
| --- | ---: | ---: | ---: |
| `amd64` | 367,321 B (77,858 insns) | **342,202 B (76,052 insns)** | **-25,119 B (-6.8%)**, -1,806 insns (-2.3%) |
| `arm64` | 348,700 B (87,175 slots) | **290,072 B (72,518 slots)** | **-58,628 B (-16.8%)**, -14,657 slots (-16.8%) |

### Compile time (`paal.tools.bench_pyqbe`) and microbenchmarks (`paal.tools.bench`)

Command: `./python -m paal.tools.bench_pyqbe --one-process --repeat 2 --arch <arch>` (43 cases, 189,867 IL lines):

| arch | `base` (`abbfab6`) | `final` (`53ad382`) | delta |
| --- | ---: | ---: | ---: |
| `amd64` | 13.390 s (0.071 ms/line) | 14.612 s (0.077 ms/line) | +1.222 s (+9.1%) |
| `arm64` | 14.555 s (0.077 ms/line) | 16.441 s (0.087 ms/line) | +1.886 s (+12.9%) |

Regression checks at `53ad382` (`./python -m paal.tools.bench game` and `numeric`, plain `-O3` CPython 3.14.10t):

- `game` (`opto/ceval`): `mandelbrot` 0.04x, `ray_nt` 0.19x, `ray_dc` 0.24x, `nbody` 0.31x, `records` 0.51x,
  `binary_trees` 0.64x, `scheduler` 0.73x, `spectral_norm` 0.80x, `fannkuch` 0.84x, `fasta` 0.85x.
- `numeric` (`opto/ceval`): `float_loop` 0.04x, `poly_chain` 0.04x, `float_accum` 0.04x, `counter_loop` 0.04x,
  `nested_loop` 0.06x, `method_loop` 0.29x, `int_loop` 0.83x.

## 5. Validation

All checks ran against a clean detached worktree snapshot of `53ad382`:

- `./python -m mypy paal`: `Success: no issues found in 607 source files`
- `./python -m ruff check paal`: `All checks passed!`
- `./python -m pytest paal -q -n 40 -p no:cacheprovider`: **3,600 passed, 169 skipped, 8 xfailed, 0 failed** (includes
  all `pyasm` `llvm-mc`/GNU `as` sweeps, `pyqbe` goldens, `test_asmemit.py`, `test_exec.py`, `test_cross_arch.py`,
  and `hir/tests`)
- `./python -m pytest paal/hir/tests --hir-refs 8 -q -n 40 -p no:cacheprovider`: **365 passed, 0 failed**
- `./python -m pytest paal/tests --engine hir -q -n 40 -p no:cacheprovider`: **400 passed, 261 skipped, 0 failed**
- `./python -m paal.tools.soak --engine hir --full`: **110 modules, 0 differing (2 known)** (13.6 min)
- `./python -m paal.tools.soak --full`: **110 modules, 0 differing (2 known)** (14.1 min)
- ARM64 QEMU (`clang --target=aarch64-linux-gnu -fuse-ld=lld` + `qemu-aarch64`):
  - C-linked `.ssa` corpus (`textonly=False`): **56 passed, 25 skipped, 0 failed**
  - C-linked `.ssa` corpus (`textonly=True`, plus linked `emit.py == asmemit.py` byte identity): **56 passed, 25 skipped, 0 failed**
  - All 6 `paal/pyqbe/tests/test_arm64_selection.py` suites under QEMU (immediates/`mvn`, `ldr`/`ldur`/`stur`,
    `cbz`/`tbz`/`tst`, literal pool, `stp`/`ldp` pairing, `csel`): **6/6 passed**
  - `paal/pyqbe/tests/fuzz.py` arm64 seeds `0..99` under QEMU: **100/100 passed, 0 failed**
