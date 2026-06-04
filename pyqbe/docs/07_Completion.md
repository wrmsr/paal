# 07 — Completion

The translation specified in the plan is complete. This closing log covers the last hardening round and records
the final state of the project.

## The last bug, found by the tests qbe doesn't run

Stage K called for sweeping the `_`-prefixed corpus files — qbe's dev/debug inputs that `tools/test.sh` excludes
from `all`. Running all 17 through the assembly differential came back clean on every target, but the *stage
dump* differential (a stricter oracle than final assembly) caught one divergence: `_bfmandel.ssa`, stages S and
R.

The dump showed our spill costs as `3000000000` where the C printed `-1294967296`, and `6200000000` where the C
printed `1905032704`. Two distinct C-isms at once:

- `Tmp.cost` is a `uint`. Brainfuck-mandelbrot's loop nests are deep enough that the loop-weighted cost
  accumulation overflows 32 bits — in C it silently wraps (`6200000000 % 2^32 = 1905032704`); in Python it just
  kept growing. Since the spiller **sorts candidates by cost**, the wrap is semantically significant: an
  unwrapped cost can invert a comparison and change which temp gets spilled. (On this corpus the final assembly
  happened to come out the same — the dump differential caught it before an input existed where it wouldn't.)
- The C prints that `uint` with `%d`, so `3000000000` displays as `-1294967296`. Same value, signed lens.

And one more lurking behind it: `Blk.loop` is an `int` that `_multloop` multiplies by 10 per nesting level —
ten levels overflows it too, and `loop` feeds the cost accumulation, rega's carve order, and the move-block
`(b->loop + s->loop) / 2` average (C truncating division, not Python floor).

All now wrapped exactly like the C: `cfg._multloop` wraps signed-32, `spill._tmpuse`/`fill_cost` accumulate
mod 2^32, the dump prints through a signed-32 reinterpretation, and rega's average wraps the sum and truncates
toward zero. After the fix, all 17 underscore files match byte-for-byte on every stage dump and every target —
and they're now a permanent part of the suite (differential tests run them; execution tests keep the test.sh
corpus, since they lack drivers).

## Final state

- **All six targets** (`amd64_sysv`, `amd64_apple`, `amd64_win`, `arm64`, `arm64_apple`, `rv64`) produce
  **byte-identical assembly** to the reference compiler for **every file in the corpus** — 76/76, 76/76, 73/73,
  75/75, 75/75, 75/75 (the deficits are skip-marked files, matching test.sh's own skips).
- Every pipeline stage dump (`-d MNCGKAILSR`) identical on all 76 files.
- Native execution (compile, link with each test's embedded C driver, run, compare output) passes for the full
  test.sh corpus; cross execution for arm64/rv64 is wired and skips cleanly without a toolchain.
- **1352 tests pass**, 124 skip (cross toolchain absent, per-target skip marks). `make check` — flake8, ruff
  (`select = ALL` modulo the documented ignore list), strict-ish mypy — green over 51 source files.
- ~15.8k lines of Python vs qbe's ~15.8k lines of C, 1:1 by directory and file.

## What was deliberately not done

- **minic** and the **tools/msel OCaml generator** — out of scope per the original instructions (the generated
  matcher tables in `amd64/isel.py` were translated as generated).
- The C's arena allocator, pool freeing, and `vnew` growth logic — replaced wholesale by Python object
  semantics; nothing observable depends on them.
- Performance work. This is a fidelity-first translation; it compiles the whole corpus in seconds, which is
  enough for its purposes as a readable, testable mirror of qbe.

## Honest notes for a future maintainer

- The differential oracle is the project's backbone. If upstream qbe moves, re-pin the submodule, rebuild the
  reference, and the suite will pinpoint any drift to a pass and stage. Port upstream diffs file-by-file — the
  function order matches.
- The deliberate C quirks are all commented at their sites (gvn's mutable open-addressing table, gcm's
  `_sinkref` emit-before-rewrite order, the oversized ABI register arrays, the int/uint wraps above, x86's
  float→int conversion semantics in fold). Resist "fixing" them; byte-identity is the feature.
- `util.py`'s module globals (`insb`/`curi`/`typ`/`T`) mirror the C's and carry the same discipline: `insb`
  slots are reassigned, never mutated in place; passes that emit backward must reset `curi = NINS` per block.
