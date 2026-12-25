# 11 — Log: pyasm Text Frontend and the qbe Corpus Milestone

*Covers stage G: the gas-dialect text frontend (amd64 and arm64) and the qbe-corpus integration — the v1 milestone
gate where pyqbe and pyasm fuse through text, and the whole qbe test corpus becomes a pyasm workload.*

## Where we are

The text frontend parses the assembly pyqbe emits and builds a Module. The result, measured against the corpus:

- **amd64-sysv**: all 75 corpus files (tls.ssa excepted — TLS is punted) assemble to objects **byte-identical to
  llvm-mc** across `.text`/`.data`/`.rodata`, and **every embedded-driver file links with both gcc and clang and runs
  correctly** — the full `tools/test.sh` experience with no system assembler in the loop. 169 corpus cases pass.
- **arm64**: all 74 files (tls + one skip-marked excepted) assemble byte-identical to llvm-mc, matching pyqbe's own
  arm64 corpus result.

pyqbe is never imported — it is invoked as a subprocess to produce the text, preserving the iron curtain. llvm-mc is
the corpus oracle (it assembles qbe's gas dialect for every target), and gcc/clang execution is the amd64 ground
truth. 319 pyasm tests pass; `make check` green over 146 source files.

## The frontend's shape

Each output section is assembled into a **single CodeBuffer**, so intra-section branches resolve and relax exactly
as a real assembler would, while cross-section and external references become relocations. A first pass records which
section each label lives in; the second pass assembles, and a branch to a same-section *local* label resolves
directly (relaxing on amd64), whereas a global symbol — even one defined in this section — relocates, because it could
be interposed (gas/llvm do the same; a corpus call to a locally-defined global confirmed it). Placing each section's
finished fragment into the Module and defining every label as a symbol at its offset completes the object.

A small per-arch `TextBackend` does the arch-specific work — operand parsing and instruction emission — while the
directive handling (sections, `.globl`, `.balign/.p2align`, the `.byte/.quad/...` data items, `.ascii`, `.comm`,
`.type/.size`, and the consciously-dropped `.file/.loc/.cfi*` debug directives) is shared.

## What the corpus taught us

The corpus is a relentless oracle. Driving the whole thing through llvm-mc surfaced a precise punch-list of gaps,
each a small, real fact about the dialect or the ISA:

**amd64.** setcc/cmov needed their *alias* spellings (qbe emits `setz`/`cmovz`, not `sete`/`cmove`); `cmov`, `mov`,
and `cvtsi2ss` are emitted bare and take a gas-inferred operand-size suffix (with the wrinkle that a cmov condition
suffix like `b`/`l` overlaps the width letters, so cmov is always treated as unsuffixed and a suffix appended);
`xchg` was missing entirely (plus its accumulator 1-byte `0x90+rd` short form, and the reg-reg operand order that
matches llvm — gas disagrees, a documented divergence we resolve in llvm's favor); `movaps` needed its store form;
absolute-address memory operands (`movq $0, 0`); and qbe quotes its float-constant labels (`".Lfp1"`), whose quotes
are gas syntax to be stripped. Two were genuine encoder subtleties caught here: the multi-byte NOP alignment fill had
to match llvm's exact table (the `66`-prefix/`2e` long forms for pads 10–15), and `0x90` decodes as `nop` only
without REX.B (with it, it is `xchg rAX, r8+`).

**arm64.** The biggest one was a lexer fact: `#` is the *immediate prefix* on arm64, not a comment — so the
line-comment marker is arch-dependent (`#` on amd64, `//` on arm64). Then: branch mnemonics use the alias spellings
(`bne`, not `b.ne`); the post-index addressing `[sp], #16` spans a top-level comma and has to be re-joined during
operand assembly; condition codes (`pl`, `ne`, ...) collide with plausible symbol names, so they are parsed as
symbols and only resolved to conditions from the mnemonic context (`cset`/`csel`); `adrp`'s bare symbol operand is a
page reference; and a negative `mov #imm` means its width-masked bit pattern (`mov w0, #-1` → `movn`).

None of these were guesses — each was a corpus file failing against llvm-mc, fixed, and re-run until byte-identical.
The spec tables stayed honest because the oracle never relented.

## Deliberate non-goals, flagged visibly

- **TLS** (`tls.ssa`, the `.tdata` section) is rejected — punted per the plan — and marked expected-unsupported in
  the corpus test rather than silently passed.
- **Relocation representation**: where llvm references a local `.L` symbol via the section symbol plus an offset
  addend, pyasm references the named local symbol directly. Both link and run identically; the section *bytes* match,
  and the amd64 link-and-run is the ground truth. (Full structural relocation parity via `.L`-symbol elision is a
  possible future polish, not a v1 requirement.)
- **amd64_win** is out of scope (linux + darwin only), so its corpus text is simply not exercised here.

## Next

Stage H — disassembly tooling (linear sweep, symbolization, reloc-annotated listings, the `python -m pyasm` CLI for
dumping objects), then atomics (I) and hardening (J).
