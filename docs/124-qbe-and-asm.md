# 124. QBE and asm, December 20

Measurements compare `b8026a1` with `2de3013` (22 commits). The machine was an amd64 Threadripper 3960X
running Linux. All performance comparisons use the same free-threaded CPython 3.15.3 with PGO and LTO. All
three backends run on that host. For arm64 and rv64, QEMU checks execution only. The Apple checks compare
assembly and Mach-O objects with LLVM on Linux; those objects were not run on macOS.

## What went wrong

* A relocation at offset zero of a data section could overwrite the first bytes of code. The in-memory linker
  calculated the right PC but wrote at the section-relative offset in the whole image. It now uses the placed
  offset for both, checks the field against its original section and aligns the absolute address. It checks
  the range of amd64 32-bit relocations and rejects GOT-relative loads because it builds no GOT.
* Offsets at `INT64_MAX` and `INT64_MIN` relative to the same base denote adjacent bytes. For example, store a
  zero long at the first one and the byte 99 at the second. Reloading the long returned 0 in place of 25,344 on
  both targets. Alias analysis now computes a signed distance modulo 2⁶⁴. The same fix handles offset addition
  that ran outside the range of the IR field, including seed 19 of the fuzzer.
* Reassociating word arithmetic created a fresh constant after normalization. A carry could leave an immediate
  too large for `addl` or `subl`. After fixing the alias offsets, the direct amd64 assembler still rejected
  85 of the first 1,000 seeds in each tier. Normalizing the new constant to 32 bits fixes both paths.
* `jnz` tests the low word. The constant 2³² takes the zero edge. On that edge a later long return or a
  deoptimization record can still need the high bits. GVN now respects the width of the observation.
  SSA renaming also updates values captured by a cold map in the block that defines them.
* Folding a 64-bit integer to single precision via a Python float could round twice. Rounding to odd at 53
  bits preserves which side of the binary32 midpoint the input is on. Cast and negation operate on the bits
  to preserve signaling NaNs. In text-only JIT code, amd64 negation builds its sign mask in a register using
  SSE2, removing a reference to an absent constant pool.
* On rv64, 420 of the first 500 generated programs failed assembly, mostly on out-of-range shifts. Another
  46 hit an unimplemented spill copy. Shift counts now use the low five or six bits according to the result
  width. Copies between stack slots use the reserved floating-point scratch for the bits. This leaves the
  integer scratch available to form either address in a large frame.
* A loop swapping 16 values in pairs elicited an impossible memory-to-memory `xchgq`. Both RISC targets
  could also try to swap memory operands. An edge with more than 64 simultaneous moves exhausted a fixed
  buffer. The allocator now follows each chain of moves iteratively. To rotate a cycle that includes memory,
  it uses a spare register or a single reusable stack slot. Arm64 expands large offsets on both ends of
  a copy, including on Apple platforms where x18 is reserved.
* One loop with 15 values crashed on return on arm64. It used x30 as scratch and, being a leaf with an empty
  frame, never saved the return address. Frame omission now accounts for x30. Apple thread-local address
  selection also marks the resolver call on amd64 and arm64 so the stack and return address are preserved.
* Adding 5,000 to an external address on arm64 or 4,294,967,297 on amd64 bypassed immediate selection after
  the GOT load. RISC-V rejected any such offset. The address and addend now go through normal instruction
  selection. Large offsets are computed separately from PC-relative relocations. Arm64 Mach-O instruction
  addends must fit a signed 24-bit field. Absolute data pointers carry the full 64-bit addend in the data.
* When the next block was the false successor, emitting a conditional branch could swap the two edges
  in place. Re-emitting the same selected function then reversed the test. The emitters now choose local
  branch targets. The usual driver emits each function once, which hid this error.
* `Builder.feed` used a separate `match` dispatch that missed subclasses of `ColdMap` (and blocked self-
  compilation of `Builder.feed`). Dispatching through the ordered registered readers handles subclasses cleanly;
  simplifying `_selsel` in `amd64/isel.py` removed the other pattern-matching self-compile refusal.
* C interoperability sweeps found aggregate calling-convention bugs on all three targets:
  - **amd64 SysV:** an over-aligned aggregate whose second eightbyte held only tail padding (for example,
    `align 16 { w }` or `align 16 { s }`) still consumed a second register, shifting later arguments and failing
    a check on float layouts; nested dark types also missed the `inmem` fallback in `_classify`. Classification
    now tracks `a.nreg` (`NO_CLASS` tail eightbytes take no register) and handles nested dark types.
  - **rv64 LP64D:** an off-by-one (`>=` instead of `>`) skipped the last available register for mixed FP/GP
    aggregates; nested structs in `_fpstruct` failed to advance `off` by `nested.size` (reading a float at the
    wrong offset, returning `1.079e-43` for `28.25`); variadic aggregates used FP registers instead of the
    integer convention; and 16-byte-aligned pairs did not skip an odd integer register (tracked via a skip mask
    in `RCall`) or align on the stack.
  - **arm64 AAPCS64:** `_isfloatv` treated over-aligned float structs and unions with tail or nested padding
    (`align 8 { s }`, `align 8 { s, s, s }`, padded unions, or nested dark types) as HFAs instead of passing
    them in integer registers. `_isfloatv` now rejects dark types, checks recursively that `max_sz == t.size`,
    and `_typclass` requires `0 < hfasz <= 4`.
* Passing or returning small or odd-sized aggregates could read past the end of the object and fault against
  an adjacent unreadable guard page on all three targets (for example, loading 8 bytes from a 1-byte struct, or
  blitting rounded-up `c.size` bytes on arm64 stack arguments). A shared `load_aggregate()` helper in
  `paal/qbe/abi.py` emits narrow power-of-two loads, `movss` for 4-byte SSE tails, and recursive little-endian
  shift/or sequences for odd tails (3, 5, 6, 7 bytes); arm64 stack blits now use `t.size`. Ten golden fixtures
  for `abi6.ssa` and `mem1.ssa` were updated to reflect the narrower, in-bounds loads.

For regression tests see `paal/asm/tests/test_linking.py`, `paal/asm/objfmts/macho/tests/test_writing.py`
and the QBE tests in `test_fuzz.py`, `test_coldmap.py`, `test_units.py`, `test_codegen_opts.py`,
`test_parallel_moves.py`, `test_rv64_selection.py`, `test_symbol_offsets.py`, `test_targets.py`,
`test_asmemit.py`, and `test_aggregate_abi.py`.
The fuzzer's independent interpreter checks both return values and the final contents of a memory buffer.
`--direct` uses QBE's asm emitter and the ELF writer. The system linker supplies the C driver in both modes.

## Generated code

Two common shapes unnecessarily produced integer booleans. A pair of single-use integer comparisons feeding
an AND or OR can branch directly, and a phi that only feeds a branch can often be bypassed. Operand evaluation
stays in place, including loads. A dedicated case removes a comparison repeated on the fallback edge.

For a guarded update (`fold_guarded_updates` in `paal/qbe/ifopt.py`), the flags from `x - d` already answer
`x < d + 1`, and the flags from `x + d` already answer `x == -d` (including across a single-comparison
owning-thread guard, as in biased refcount increments). The arithmetic moves up to the branch, retaining the
sum or difference for the conditional store on amd64 and arm64 (`subs`/`adds`). A byte compare-and-swap that
feeds only a branch also uses the flags directly. Arm64 compares against the expected byte using a register
shift and keeps the retry path for a failed exclusive store.

The 11 optimizing-tier inputs in `paal/qbe/tests/jitcases` yielded these totals. Sizes come from the assembled
code. Instruction counts here are static counts in the assembly listing, excluding labels and directives.

| Target | Original bytes | New bytes | Reduction | Original instructions | New instructions |
| --- | ---: | ---: | ---: | ---: | ---: |
| amd64 | 323,402 | 301,518 | 6.77% | 71,359 | 65,148 |
| arm64 | 281,008 | 264,384 | 5.92% | 68,450 | 64,296 |

All 11 functions shrank on both targets. The other 32 captures have identical output in the default benchmark.
A separate sample of 405 optimizing functions from `http_ping` (492,384 IL lines) covered newer patterns
including byte atomics and biased refcount updates. Keeping the last capture per function and compiling the
same IL before and after the code generation changes reduced:

- **amd64:** `2,184,041 -> 2,141,755` bytes (`-42,286` B, `-1.94%`), `484,293 -> 469,833` static instructions
  (`-14,460`, `-2.99%`; guarded-increment flag reuse alone removed `1,538` instructions).
- **arm64:** `1,881,672 -> 1,838,408` bytes (`-43,264` B, `-2.30%`), `441,263 -> 430,431` static instructions
  (`-10,832`, `-2.45%`; guarded-increment flag reuse alone removed `1,736` instructions).

The IL contains absolute addresses from the process that recorded it, so that captured code was never executed.

On rv64 an instruction that only reads the low word can take a long operand directly. This removed 16 sign
extensions in three assembly fixtures, including 14 in `loadpart`. The 64-bit compare and branch instructions
still need correctly extended operands when lowering word tests.

### Application footprint and timing (`x/hirvary.py --foot`)

Comparing `b8026a1` (`before`) and `2de3013` (`after`) across the four core real workloads with PGO+LTO
CPython 3.15.3t (`--jobs 6 --repeat 6`, both orders):

| Workload | Gen insns (`before -> after`) | Gen 64B lines (`before -> after`) | Median ms (A->B) | Median ms (B->A) |
| --- | ---: | ---: | ---: | ---: |
| `http_ping` | 289,731 -> 281,313 (-2.9%) | 7,882 -> 7,653 (-229, -2.9%) | 6.135 -> 6.183 (+0.8%) | 6.291 -> 6.338 (+0.7%) |
| `marshal` | 122,826 -> 121,177 (-1.3%)* | 1,446 -> 1,412 (-34, -2.4%)* | 1.958 -> 1.900 (-3.0%) | 2.114 -> 2.188 (+3.5%) |
| `sql_render` | 338,815 -> 331,928 (-2.0%) | 3,044 -> 2,999 (-45, -1.5%) | 2.256 -> 2.203 (-2.4%) | 2.260 -> 2.256 (-0.2%) |
| `json_stream` | 4,969,089 -> 4,843,570 (-2.5%) | 3,058 -> 2,964 (-94, -3.1%) | 5.087 -> 4.998 (-1.8%) | 3.609 -> 3.624 (+0.4%) |

*(\* Order A->B showed 128,222 -> 117,557 gen insns and 1,462 -> 1,402 lines on `marshal`.)*
Generated instructions fell 2.0-2.9% and executed 64B cache lines fell 1.5-3.1% across all four workloads.
External host load averaged 11-20 during the timing runs (producing bimodal spikes on `json_stream` A->B and
`marshal` B->A), so steady-state wall time is essentially flat within measurement noise.

## Time in the compiler

Pinned to an idle physical core (CPU 23; every run verified `elapsed - (user + sys) <= 7 ms`) with
`PYTHONHASHSEED=0`, warming up the selected pipeline and summing the best of three compiles per case. The
timed call `records_to_code` takes pre-parsed IL records through the Builder, QBE passes and assembler,
returning a self-contained text section. The JIT normally builds the QBE function directly from MIR. These
figures measure backend work and include Builder overhead. They exclude text parsing, the HIR passes,
profiling and execution.

| Passes | Target | Inputs | Original (`b8026a1`) | New (`2de3013`) | Time saved | Original bytes | New bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Optimizing | amd64 | 43 | 19.652 s | 15.370 s | 21.8% | 750,183 | 728,299 |
| Optimizing | arm64 | 43 | 21.613 s | 15.944 s | 26.2% | 668,440 | 651,816 |
| First tier | amd64 | 32 | 11.220 s | 8.668 s | 22.7% | 459,878 | 459,878 |
| First tier | arm64 | 32 | 12.583 s | 8.962 s | 28.8% | 406,704 | 406,704 |

The full set has 189,867 lines. The largest function (`base_parse__parser_L512`) accounts for 51,453 of those;
its compile time went from 7.654 to 6.128 seconds for amd64 (-19.9%) and from 8.389 to 6.423 seconds for arm64
(-23.4%), with identical code size. The 11 optimizing-tier inputs alone compiled 21.7% faster on amd64
(8.348 -> 6.537 s) and 26.0% faster on arm64 (9.123 -> 6.755 s). The first-tier rows restrict the input to the
32 baseline captures, 98,727 lines in all.

### What changed

* Find live blocks of a variable that needs SSA renaming by walking its uses back to definitions. One large
  input had over 28,000 temporaries and only one variable needing that walk. Reuse valid CFG and dominator
  information. Separate counting uses from building lists of individual uses.
* Keep full live-in and live-out sets. Compute peak register counts only for loop members unless dumping
  liveness. Batch large loop unions in a temporary array capped at 32 bytes per member block. Small loops and
  sparse numbering stay on the sparse path. Over all 43 cases the union step alone went from 219 to 34 ms
  on amd64 and 248 to 39 ms on arm64, with matching sets and counts at every loop header.
* Index outgoing register assignments once per block, avoid identity moves and reserve caller-saved registers
  by mask when no live binding conflicts. Propagate stack-slot conflicts only to uncolored neighbors. Reuse
  memory access classification across arm64 instruction-pairing windows.
* Avoid per-instruction `.copy()` during emission (allocating local copies only when operands need rewriting),
  cache encoder bytes directly for memoization, and share amd64 operand preparation between the text and direct
  emitters (~150 lines removed).
* Represent labels as boundaries between pieces in the assembler. A fixed-width buffer takes one layout pass.
  In a buffer with relaxable branches, recalculate the suffix after the first growing branch, including any
  alignment padding.

I also tried scheduling liveness updates with a worklist of predecessors. It matched all live-in and live-out
sets on both targets, but the arm64 solver took 3.73 seconds against 3.49 in alternating runs. The current
implementation keeps reverse scans and skips blocks whose successors have unchanged inputs.

### Emission and linking

On `x/asmbench.py --repeat 7` (PGO+LTO 3.15.3t, CPU 12, `b8026a1 -> 2de3013`):

- `amd64 qbe emit+fin`: `58.42 -> 54.95 ms` (`-5.9%`, `lay` `2.36 -> 1.92 ms`)
- `arm64 qbe emit+fin`: `112.87 -> 92.67 ms` (`-17.9%`, `lay` `1.78 -> 0.89 ms`)
- `CodeBuf finish 1k`: `2.21 -> 1.79 ms` (`-19.0%`) on amd64, `1.54 -> 1.18 ms` (`-23.4%`) on arm64
- `CodeBuf cascade200`: `1.82 -> 1.64 ms` (`-9.9%`)

In a separate rv64 measurement alternating the old instruction table search and the precomputed lookup on
identical selected functions (190 functions from 80 inputs, median of ten rounds after two warmups), thread
CPU time went from 61.8 to 43.6 ms with identical assembly.

The new section bounds and displacement checks cost time. In an initial version each relocation paid for
an exact width lookup. In the final version that lookup runs only in the last seven bytes or at an invalid
offset. All supported fields fit when eight bytes remain.

## Checks

* **On `e10f97f` (covering all codegen, emitter, and guarded-update changes):**
  - **54,000 QBE fuzzer comparisons passed (0 failures):** 6,000 direct optimizing + 6,000 direct first-tier on
    each of `amd64` and `arm64`, plus 10,000 text-mode seeds on each of `amd64`, `arm64`, and `rv64`.
  - **460,800** generated executions tested guarded-increment wraparound and skipped-store paths on `amd64`
    and `arm64` (0 failures).
  - Whole-tree pytest (`paal`, PGO+LTO): **5,206 passed**, 22 skipped, 8 xfailed, 214 subtests passed.
  - Full differential soak against CPython (`paal.tools.soak --full`, threshold 1, 3 rounds): **111 modules,
    0 differing (5 known)**.
  - Emulated `qemu-aarch64` Python JIT tests: **19 passed**, including atomics, inlined loops, refcount cold
    deopt, guarded increments, and assembler loops.
* **Earlier targeted stress runs:**
  - 10,000 randomized assembler layout buffers (`1,299,312` pieces, `369,448` relaxed jumps) matched a
    reference layout calculation.
  - 72,000 randomized parallel-move groups (`2,040,524` moves) and 3,000 executed permutations (including
    floating-point values and 64 KiB frames) passed; 298 symbol-offset cases passed across object/text emitters.
  - Cross execution covered all arm64 and rv64 QBE cases (63 ran on rv64, 1 marked skip).
* **On final `2de3013` (after adding the two aggregate-ABI commits `146e3d9` and `2de3013`):**
  - `make fix && make check` (`flake8`, `ruff`, `mypy` across 1,205 source files): **0 issues**.
  - Full `paal/qbe` + `paal/asm` suite: **2,484 passed**, 17 skipped, 7 xfailed (including all 13 C-interop and
    guard-page tests in `test_aggregate_abi.py`, which test 420 `mprotect(PROT_NONE)` page-boundary cases).
  - External C-interop ABI stress sweeps: **12,280 / 12,280 passed** across `amd64`, `arm64`, and `rv64`
    (`abistress` 5,530, `abiargs` 3,600, `align8` 3,150).
  - Offline `x/selfcompile.py --arch both --jobs 16`: **16,523 / 16,529 compiled** (6 explicit refusals:
    5 `LOAD_BUILD_CLASS`, 1 `CALL_INTRINSIC_2`; 0 errors).
  - Invariant & cross-arch suite (`test_cross_arch`, `test_pin`, `test_independence`, `test_lazy_imports`):
    **25 passed**, 2 skipped.
  - Quick differential soak (`paal.tools.soak`, 24 modules, threshold 2, 3 rounds): **0 differing (2 known)**.
  - *(Not re-run on `2de3013` after `e10f97f`: the 111-module `--full` soak, 54,000-seed scalar QBE fuzzer, and
    19-test QEMU arm64 JIT run; `146e3d9` and `2de3013` only modified aggregate `O.argc`/`O.parc`/`J.retc` ABI
    lowering, which HIR does not emit.)*

## Repeating the measurements

The changes leave the C++ runtime untouched. Use the same PGO+LTO free-threaded CPython 3.15.3t interpreter,
extension and benchmark driver for both trees. On Linux, choose an idle physical core in place of CPU 23 if
necessary.

```sh
old=$(mktemp -d)
git archive b8026a1 | tar -x -C "$old"
cp paal/_rt*.so "$old/paal/"
cp paal/tools/bench/bench_qbe.py "$old/paal/tools/bench/"
py=/path/to/3.15.3t-pgo-lto/bin/python3
for tree in "$old" "$PWD"
do
    (
        cd "$tree" || exit 1
        export PYTHONPATH=$PWD PYTHONHASHSEED=0
        for arch in amd64 arm64
        do
            taskset -c 23 "$py" -m paal.tools.bench.bench_qbe --one-process --repeat 3 --arch "$arch"
            taskset -c 23 "$py" -m paal.tools.bench.bench_qbe --one-process --repeat 3 --arch "$arch" --fast base_
        done
        taskset -c 23 "$py" x/asmbench.py --repeat 7
    )
done
```

Use `--profile 40` and one case name to look inside the compiler. For example, `base_parse__parser` selects
the 51,453-line parser. For application timing use an idle host, one job per last-level cache. The instruction
counts require Linux single-stepping. Run the timing comparison again with the variants in the opposite order.

```sh
programs=http_ping,marshal,sql_render,json_stream
"$py" x/hirvary.py "$programs" --foot --jobs 6 --repeat 6 "before=@$old;" after=
"$py" x/hirvary.py "$programs" --foot --jobs 6 --repeat 6 after= "before=@$old;"
```

For the differential tests use a Linux host with a native C compiler, arm64 and rv64 cross compilers with
static libraries, `qemu-aarch64` and `qemu-riscv64`. The ELF object tests for amd64 and arm64 exercise the
same emitters used by the JIT.

```sh
for arch in amd64 arm64
do
    ./python -m paal.qbe.tests.fuzz --target "$arch" --seeds 0 10000 --jobs 16
    ./python -m paal.qbe.tests.fuzz --target "$arch" --direct --seeds 0 6000 --jobs 16
    ./python -m paal.qbe.tests.fuzz --target "$arch" --direct --fast --seeds 0 6000 --jobs 16
done
./python -m paal.qbe.tests.fuzz --target rv64 --seeds 0 10000 --jobs 16
./python -m pytest -n 16 --dist=worksteal paal/qbe paal/asm
./python x/selfcompile.py --arch both --jobs 16
./python -m paal.tools.soak --full
```
