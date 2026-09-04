# 06 — Multi-Arch: arm64 and rv64

This log covers the translation of the two remaining architectures — `arm64/` (with its apple variant) and
`rv64/` — plus their integration into the pipeline driver and the test suite. With this, every target the C
reference supports is supported here, and every one of them produces **byte-identical assembly** to the reference
across the full test corpus.

## Where we are

| target       | corpus result    |
|--------------|------------------|
| amd64_sysv   | 59/59 identical  |
| amd64_apple  | 59/59 identical  |
| amd64_win    | 56/56 identical (3 skip-marked) |
| arm64        | 58/58 identical (1 skip-marked) |
| arm64_apple  | 58/58 identical (1 skip-marked) |
| rv64         | 58/58 identical (1 skip-marked) |

1063 tests pass, 124 skip (cross-execution tests skip without a cross toolchain; skip-marked corpus files per
target). `make check` (flake8, ruff, mypy) green over 51 source files. Total translation now ~15.8k lines of
Python against qbe's ~15.8k lines of C — an almost eerie 1:1, which is what a near-direct translation should
look like.

## arm64 (~1.7k lines: types, abi, isel, emit, targ)

The interesting parts, in the order they bit:

- **AAPCS64 classification** (`abi.py`). The C classifies aggregates into register pieces with a `Class` struct
  holding `reg[2]`/`cls[2]` arrays. HFAs (homogeneous float aggregates, up to 4 members) are detected by
  `isfloatv`; the `hfasz` computation relies on `kwide(Kx) == 1` because `(-1) & 1 == 1` — kept as-is with a
  comment rather than "fixed."
- **The oversized-register-array trick.** This was the one real bug of the stage, and it crashed three corpus
  files (`abi1`, `abi6`, `abi8` — the aggregate-heavy ABI tests). C declares `gpreg[12]` but initializes only 8
  registers; classification freely advances its cursor past the real registers when the file is exhausted,
  reads *zeros* into `c->reg[]`, and then `argsclass` notices `ngp`/`nfp` went negative and demotes the class to
  `Cstk` — the junk register assignments are never used. My Python tuples had exactly 8 entries, so the same
  read was an `IndexError`. Fix: pad the tuples to C's declared sizes with zeros, with a comment explaining why
  the dead entries exist. (Same pattern, same fix in rv64 with `gpreg[10]`.)
- **Apple TLS** (`isel.py _fixarg`): thread-local addresses on arm64_apple lower to a chain ending in an
  indirect `call` through the tlv descriptor — a faithful five-`emit` sequence built backward.
- **Logical immediates** (`arm64_logimm`): the bit-trickery (rotate-invariant pattern detection via multiply
  spreading) ports directly once everything is masked to 64 bits.
- **Emit** (`emit.py`): the assembly formatter has frame-size *variants* — separate template strings selected by
  whether the frame fits various immediate widths, plus `%W/%L/%S/%D/%?/%=/%0/%1/%M` escapes. The first
  space→tab substitution quirk of the C's `emitf` is preserved. Frame layout (`_framelayout`) computes padding
  so locals stay 16-aligned under the saved-register area.
- **Varargs**: arm64 has *two* va_list ABIs — the standard AAPCS64 5-slot struct and Apple's char-pointer — so
  `abi.py` carries `_arm64_selvastart/_apple_selvastart` and matching `selvaarg` pairs, switched by target.

## rv64 (~1.7k lines: types, abi, isel, emit, targ)

- **FP/int aggregate classification**: the RISC-V calling convention passes small structs with float members in
  FP registers when a `fpstruct` scan finds ≤2 fields of the right shapes (`_CFPINT` marks mixed int+fp pairs).
  The `Class.off[2]` offsets drive split loads/stores in `_sttmps/_ldregs`.
- **12-bit immediates**: `isel.py` classifies constants by the op table's `imm` column (`rv64_op()` cached out
  of the generated `OPS` rows) and the `-2048 <= bits < 2048` window; everything else is materialized through a
  temp.
- **Comparison lowering**: rv64 has only `slt/sltu` plus `seqz/snez`, so `_selcmp` is a sign/swap/negate table;
  float ordered/unordered comparisons combine `ceqd/ceqs` self-compares with `and`. One mypy/ruff dance here:
  trailing `die()` after an if/elif ladder needed to be a bare statement, not `return die(...)`.
- **The `extsw` store fixup in `_selcall`** mutates `util.insb[util.curi]` right after an `emit` — the C edits
  the instruction it just emitted in place; the translation does the same through the module-global cursor.
- **Emit**: `_emitaddr`/`_loadaddr`/`_fixmem` cooperate to keep memory operands within reach of `lui+addi`
  pairs; the varargs save area sits above the frame and `rv64_emitfn` emits the register spills for it.

## Driver and tests

`main.py:_targets()` now lists all six targets and `_deftgt()` picks by platform (linux/amd64 → `amd64_sysv`,
darwin/arm64 → `arm64_apple`, etc.), exactly like the C's conditional compile of `Deftgt`.

New `tests/test_targets.py`:

- `test_asm_matches_reference` — the corpus × all six targets, byte-for-byte against the reference binary
  (built once per session by the `qbe_ref` fixture). This is the central oracle now: 348 assembly comparisons.
- `test_exec_cross` — arm64/rv64 execution under qemu with a static cross gcc, mirroring `tools/test.sh`'s
  `find_cc_and_qemu`; skips cleanly when the toolchain isn't installed (the sandbox has none, so these all skip
  here — the structure matches test.sh's exit-77 convention).
- `harness.target_skipped` now uses test.sh's exact grep (`skip.* $TARGET\( .*\)\?$` on line 1), shared by the
  native-exec test too.

## What's left

Stage K odds and ends: a README for the package, a final pass over the docs, and any cleanup that falls out of
rereading the diff. The translation itself — parser, all middle-end passes, all back ends, all six targets — is
complete and verified.
