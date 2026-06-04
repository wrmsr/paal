# 12 — Completion: pyasm v1

The pyasm v1 milestone is complete. This closing log covers the final hardening round (stage I atomics, stage J
hardening) and records the finished state of the pure-Python assembly toolbox.

## Final state

pyasm assembles, disassembles, and emits/reads relocatable object files for **amd64** and **arm64** across **Linux
(ELF)** and **Darwin (Mach-O)**, with an in-memory linker for the JIT path. Pure Python 3.14 stdlib; pytest is the
only test dependency.

- **~7,100 lines** across 62 source modules; **340 tests pass**, 3 skip (the qemu cross-exec without a libc, the TLS
  corpus file). `make check` (flake8 / ruff `select = ALL` modulo the documented ignore list / strict-ish mypy) is
  green over 155 files.
- **Every instruction encoding is proven byte-for-byte against llvm-mc**, with the GNU assembler as a cross-check —
  ~6,200 amd64 and ~1,000 arm64 sweep cases. Decode is validated by semantic round-trips and a capstone
  instruction-boundary cross-check.
- **The whole qbe compiler-backend corpus is a pyasm workload**: every file assembles, on both architectures, to
  ELF objects byte-identical to llvm-mc across `.text`/`.data`/`.rodata`. The amd64 objects **link with gcc *and*
  clang and run correctly** against the embedded C drivers; arm64 objects link with the cross linker and run under
  qemu. The same corpus through the **darwin (Mach-O) targets** matches llvm-mc structurally (`__text` bytes +
  relocation records) on 69/76 amd64_apple and 73/76 arm64_apple files; the remaining handful are
  atom-model-relocation edge cases, marked `xfail` with precise reasons.
- **The JIT seam is proven**: fluent-assemble → resolve relocations in memory → `mmap` → `ctypes`-call runs real
  functions on native amd64; the arm64 equivalent runs no-libc programs under qemu.

## The arc (stages A–J)

- **A** — arch-neutral core: errors, bits, labels, the relocation/fragment/buffer machinery (with branch
  relaxation), sections/symbols/modules.
- **B/C** — the arm64 and amd64 codecs: one declarative spec table per arch driving encode, decode, and print;
  arm64's fields-own-bits model with alias rows, amd64's structural roles over the ModRM/SIB/REX machinery. Both
  shaken out against llvm-mc until byte-identical.
- **D** — the fluent assemblers and the in-memory linker; the first real execution (mmap+ctypes, qemu).
- **E/F** — the ELF and Mach-O writers/readers; gcc/clang link-and-run, structural diffs against llvm-mc.
- **G** — the gas-dialect text frontend and the corpus integration — the fusion point, where pyqbe's text becomes
  pyasm objects.
- **H** — the disassembler: sweeps, symbolized listings, reloc annotation, and the `python -m pyasm` CLI.
- **I** — atomics: amd64's lock-prefix family + fences, arm64's LSE atomics.
- **J** — the fail-closed audit, README, and this log.

## The last round

**Atomics (I)** added the starter set for the free-threaded refcount work the JIT will eventually do itself: the
amd64 `lock` prefix (modeled on `Amd64Instruction.lock`, encoded/decoded/printed/round-tripped), the `xadd`/`cmpxchg`
RMW carriers, the fence family (the fixed-suffix `0f ae` forms, which required teaching the decoder to discriminate
candidates by their suffix bytes), and `pause`; and arm64's `cas`/`swp`/`ldadd` LSE atomics in their relaxed and
acquire-release forms atop the acquire/release loads/stores and exclusives from stage B. All byte-identical to
llvm-mc with `+lse`. The memory-order and size space is wide; the design takes new variants as cheap additional spec
rows, which is exactly the "pave the way for expansion" the brief asked for.

**Hardening (J)** added an explicit fail-closed audit — a test module that exercises every raise path: unknown
mnemonics, out-of-range immediates and branch displacements, garbage bytes, TLS operators, unsupported sections and
directives, malformed objects, duplicate symbols, the rsp-as-SIB-index trap. The contract the brief insisted on —
*always know when you can't handle something and consciously blow up* — is now itself under test. A corpus object
assembles in ~2.4 ms; performance was never a goal but the toolbox is pleasant to use.

## Deliberate non-goals (flagged, not hidden)

- **TLS** is recognized and rejected everywhere it could appear (the reloc vocabulary, the text operators, the
  `.tdata` section). The one corpus file that uses it is marked expected-unsupported, not silently skipped.
- **rv64** is representable (the `Arch` enum, the `EM_RISCV`/object-format seams) and cleanly unsupported in the
  codecs — adding it is a new `rv64/` package mirroring the existing two, which is the whole point of the per-arch
  module shape. Nothing in the core assumes two architectures.
- **Windows objects** and **AVX-512 / vector / privileged / IO** instructions are out of scope by design.
- **Relocation representation**: where llvm references a local `.L` symbol via a section symbol plus addend, pyasm
  references the named local symbol directly. Both link and run identically; the section *bytes* match and the
  amd64 link-and-run is the ground truth. Full `.L`-elision parity is a possible future polish.

## Honest notes for a future maintainer

- **The differential oracle is the backbone.** llvm-mc proves every encoding; the qbe corpus proves the whole
  pipeline end to end. If you add an instruction, add its sweep — an untested spec should not merge. If you touch
  the encoder, the corpus byte-diff will tell you immediately.
- **Match llvm on tie-breaks.** Where gas and llvm disagree (xchg operand order, for one), we follow llvm and the
  cross-check documents the divergence rather than weakening to the looser oracle.
- **The deliberate subtleties are commented at their sites**: the rel8/rel32 `allow_symbol` split, the nop/REX.B
  decode guard, the fence suffix discrimination, the Mach-O in-place vs ADDEND-pair addend conventions, the
  arch-dependent `#`-is-an-immediate-or-a-comment lexer fact. Resist "simplifying" them; they are load-bearing.
- **The Mach-O writer is structurally validated but not executed here** (no Darwin in the sandbox). It is
  byte-identical to llvm-mc in `__text` and matches every relocation record across most of the corpus; whole-file
  parity differs only in llvm's cosmetic string-table ordering. The Mach-O atom model is the deepest unverifiable
  corner — section-relative relocations for `L`-prefixed local symbols, section alignment, and the
  resolve-vs-relocate decision for intra-module calls (which differs by arch: amd64 relocates, arm64 resolves) are
  implemented and structurally matched; the last few percent (`X86_64_RELOC_SIGNED_N` trailing-immediate relocs,
  global-function call resolution) are `xfail`-marked. A live check on a Mac is the validation left for the user, and
  the `xfail` set is where to start.
- **When pyqbe and pyasm finally fuse for real** (pyqbe emitting `Instruction`s directly instead of text), the text
  frontend becomes redundant but the codecs, object writers, and linker are exactly what that fused back end needs —
  the text dialect was always the temporary bridge, and it did its job: it made the entire qbe corpus a pyasm test
  workload on day one.
