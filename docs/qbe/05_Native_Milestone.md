# 05 — Log: Back-End Complete, Native Milestone

*Covers: `spill`, `rega`, `amd64/isel`, `amd64/emit`, `amd64/winabi`, target wiring, and the execution test layer.
Ends with pyqbe compiling every corpus test to byte-identical assembly that links and runs correctly.*

## Headline

**pyqbe is now a working native compiler on amd64.** For every one of the 59 corpus `.ssa` files:

1. `-d` dumps at **all ten** pipeline stages (`M N C G K A I L S R`) match the reference C compiler **exactly** —
   the temp-counter normalization from doc 04 is gone; with the back-end consuming the same `newtmp` values as the
   reference, equality is byte-for-byte everywhere.
2. The emitted assembly is **byte-identical** to the reference for `amd64_sysv` (59/59) and `amd64_win`
   (56/56, 3 skip-marked).
3. The `tools/test.sh` equivalent (`tests/test_exec.py`) passes: assembly is compiled by the system `cc`, linked
   against the test's embedded C driver, executed with argv `a b c`, and stdout/exit status match the embedded
   expectations. Mandelbrot renders, queens solve, varargs vararg.

Suite: **715 tests**, ~90s. `make check` green.

The first end-to-end assembly comparison (`sum.ssa`) was byte-identical on the *first run* — the cumulative payoff
of the per-pass differential discipline: by the time emission existed, everything feeding it was already proven.

## What was built

- **`spill.py`** — cost analysis (loop-weighted) and the reverse-rpo spill walk: `_limit`/`_limit2` evictions
  (Python `sort` with keys reproducing the qsort comparators — stability matches glibc's mergesort behavior on
  ties), the back-edge/loop-header heuristics, parallel-copy handling at calls (`_dopm`), packed 4/8-byte slot
  assignment with the slot4≤slot8 hole invariant.
- **`rega.py`** — `_RMap` (parallel arrays + register bitset), `_ralloctry` with hint preference and the wait-list
  register rotation, the recursive parallel-move resolver (`_pmrec`, with its shared class accumulator passed as a
  1-cell list, swap-cycles included), the loop-nest block ordering (`carve`), shared-edge copy hoisting, and new
  edge blocks appended to the layout tail. C's `Ref *` argument slots (sorted by hint priority, then written
  through) became a tiny `_RefSlot` get/set wrapper over instruction args and addressing-mode fields.
- **`amd64/isel.py`** — `fixarg`'s eight else-if cases (float-constant stashing into `.Lfp` literals, indirect-call
  temps, >32-bit immediates, fast-local addresses, GOT/TLS sequences, address operands, `$sym(%rip)` memory
  rewrites, cmov constants); division/remainder lowering onto RAX/RDX with the sign/zero extension dance; shift
  counts through CL; the unsigned↔float conversion expansions; cmp/sel/jump selection against the flag-setter
  scan; and the **mgen matcher**: `Oaddtbl`/`match`/`matcher` tables extracted mechanically from the C source and
  interpreted by `util.runmatch`. C's `sel(Ins i)` by-value parameter became an explicit `.copy()`; the C trick of
  *patching the just-emitted instruction* (`i = curi` after `emiti`) maps cleanly onto patching
  `util.insb[util.curi]`.
- **`amd64/emit.py`** — the `_OMAP` format table (order-preserving linear match, exactly as C searches it) and the
  `_emitf` interpreter with the `+`/`-` two-address conversion prefixes, all `%`-escapes, and the gas-arithmetic
  trick (`movl %0>>32, 4+%=`) passing through as literal text; every `emitins` special case (3-address imul, the
  sub negation trick, float neg via xorps with a stashed sign mask, big-constant copies, slot-to-slot moves through
  xmm15, TLS/GOT `addr` variants, cmov); sysv and winabi frame layout/prologue/epilogue with the per-emitter label
  counters (`id0`) preserved as module state.
- **`amd64/winabi.py`** — the full Windows x64 ABI in its distinctive style: single register-slot counter,
  by-copy structs (non-1/2/4/8 sizes) blitted to allocas, shadow space, float→int register duplication for varargs
  calls, and the `void**` va_list.

## Bugs caught by the differential suite during this stretch

Remarkably few, and all shallow:
- The conditional-jump suffix selection was inverted (C picks the *non-negated* suffix when it swaps successors
  for fall-through; I had it backwards). Caught by the first `-d`-exact run.
- `extract_section` initially missed `test.sh`'s `sed 's/#$//'` — qbe protects trailing whitespace in expected
  output with a trailing `#` (mandel's spaces). One test failure, fixed by replicating the sed pipeline exactly.
- A handful of lint-level issues (variable shadowing across the long `rega()` body, mypy narrowing).

## Where this leaves the port

Everything except the arm64 and rv64 backends is translated and proven: shared core 100%, amd64 100%. The corpus
exercises the whole pipeline through real execution. Remaining: `arm64/{targ,abi,isel,emit}` and
`rv64/{targ,abi,isel,emit}` — validated by the same assembly-differential approach (`qbe -t arm64` / `-t rv64`
reference outputs need no cross toolchain), plus qemu execution when toolchains are present.
