# 10 — Log: pyasm Assemblers, In-Memory Linking, and Object Files

*Covers: the fluent assemblers and the in-memory linker (stage D), and the ELF64 and Mach-O object writers/readers
(stages E and F) — the point where pyasm stops being a codec and starts producing artifacts that run.*

## Where we are

pyasm now goes the whole way from fluent assembly to executable artifacts, and both ends are proven by running real
programs:

- **JIT path (the 99% use case)**: assemble with the fluent API → resolve relocations into a flat image → `mmap`
  executable → call via `ctypes`. On native amd64 this runs: a leaf `add(a,b)`, a `sum_to(100) == 5050` loop that
  exercises rel8→rel32 branch relaxation, and a two-function module whose `call` is resolved by the in-memory linker
  (returns 42). On arm64, fluent-assembled no-libc programs link with the cross linker and **run under qemu**, their
  exit status the assertion.
- **Object path (the testing/storage goal)**: ELF `.o` files that **gcc and clang both link and run** on native
  amd64 — including an external `call` and a `.data` reference — and arm64 ELF `.o` files that link with cross-`ld`
  and run under qemu (CALL26 / ADR_PAGE21 / ADD_LO12). Mach-O `.o` files structurally match `llvm-mc`'s for both
  arches (amd64 `__text` byte-identical), with Darwin execution left for the user's machine.

`make check` green over 135 source files; 76 pyasm tests, ~1.6s.

## Stage D — fluent assemblers + in-memory linking

The assemblers are thin: a shared `AssemblerBase` owns a `CodeBuffer` and label management; each arch adds an
`emit(mnemonic, *operands)` that runs the operands through its encoder and appends the bytes (and any relocations) to
the buffer, plus a curated handful of named conveniences (`ret`, `push`, `mov`, `stp`, ...). The register constants
are reachable through the instance (`asm.X29`, `asm.RAX`) via the `*Registers` mixin, as the usage example wanted.

The interesting parts are branches to fragment-local labels, where the two arches diverge exactly as their ISAs do:
- **arm64** is fixed-width, so a label branch is a `CodeBuffer` *patch*: emit a 4-byte placeholder, and at finish
  time (once the label offset is known) re-encode the branch with the resolved byte delta. The encoder already
  accepts an int displacement, so the patch encoder just calls it.
- **amd64** branches *relax*: `jmp`/`jcc` to a label start as rel8 (2 bytes) and grow to rel32 (5/6 bytes) if the
  target is out of `int8` reach, driven by the buffer's grow-only fixpoint. Alignment padding uses the canonical
  multi-byte NOP sequences so it matches what gas/llvm emit.

One materialization convenience landed: arm64 `mov_imm` emits a single `movz`/`movn`/logical-`mov` when the value
allows, else a `movz`+`movk` chain — the only place the fluent layer expands one call into several instructions, and
it is named to say so.

`linking.py` is the JIT seam. `link_module` lays a Module's sections out at a chosen base address, assigns every
defined symbol its address, and applies each relocation by patching the bytes — a mini static-linker-into-one-image.
`resolve_fragment` does the single-fragment case. The per-arch `Linker` subclasses know how to patch each relocation
kind (amd64 PC32/PLT32/ABS64; arm64 CALL26/JUMP26/ADR_PAGE21/ADD_LO12/LDSTn_LO12/ABS64). The object-file writers and
this resolver consume the **same** `Relocation` records — the design's central bet, now load-bearing.

## Stage E — ELF64

A straight `struct`-packing writer for `ET_REL`: the allocated sections (text/rodata/data, bss as NOBITS), a symbol
table ordered null → section symbols → other locals → globals with `sh_info` marking the first global, `.rela.*`
tables with explicit addends, the two string tables, and an empty `.note.GNU-stack`. The per-arch delta is just the
machine id and the relocation-kind → ELF-type map. The reader parses the same subset back (for the differential
tests and the disassembly tooling), raising on anything outside it.

The differential here is three-layered and each layer earned its keep:
1. `readelf`/`llvm-readobj` parse our objects and agree on structure.
2. A structural diff against `llvm-mc -filetype=obj` confirms our relocation *types and offsets* match the reference.
3. **gcc and clang link our objects and the programs run.** This last layer caught the stage's one real bug: the
   rip-relative relocation offset pointed at the ModRM byte instead of the disp32 field one byte later. The
   byte-comparison tests could not see it (the disp bytes are zero either way), and the in-memory resolver happened
   not to exercise that exact path — but the moment a real linker patched four bytes starting at the ModRM, it
   corrupted the instruction and segfaulted. Fixed to `+1` (the disp follows the 1-byte ModRM; rip-relative never has
   a SIB), and gcc/clang/qemu all went green. A vindication of insisting on execution, not just byte-matching.

## Stage F — Mach-O

The fiddliest writer, and the one we can't execute here, so it is validated structurally against `llvm-mc`. An
`MH_OBJECT` with one anonymous `LC_SEGMENT_64` holding the sections (with `__bss` zerofill last), then
`LC_BUILD_VERSION` (macOS 11.0, the oldest-compatible floor), `LC_SYMTAB`, and `LC_DYSYMTAB` recording the
locals/extdef/undef index ranges. The relocation addend conventions differ per arch exactly as ld64 expects, and
this is the subtle part:
- **x86_64** carries the addend *in the instruction bytes*. Our encoder stores the ELF-native `addend − 4` form for
  pc-relative references, so the writer recovers the user addend (`+4`, the supported cases having no trailing
  immediate) and writes it into the disp/rel field; the linker applies the pc adjustment via `r_pcrel`. The
  `__text` bytes come out byte-identical to llvm's.
- **arm64** carries a nonzero addend in a *separate* `ARM64_RELOC_ADDEND` entry emitted immediately before its
  companion `PAGE21`/`PAGEOFF12`, in descending-address order — matching ld64's convention, confirmed against llvm.

Whole-file byte parity with llvm differs only in llvm's cosmetic string-table string ordering (a one-byte size
difference); the structure, symbols, and every relocation record match. The differential test compares
relocations *semantically* (by symbol name, since the two writers order their symbol tables differently and thus
assign different raw symbol indices) — the right call, since byte-identical symbol indices were never the goal.

## Design notes that held up

- **Relocations as the lingua franca** is the spine of the whole thing. The encoder emits them, the assembler
  threads label-targeted ones through fragment placement, the object writers serialize them per-format, and the
  in-memory linker resolves them — all off one record type. Adding Mach-O meant writing a new *consumer*, not
  touching the producers.
- **Distinct width-view registers and fail-closed everything** kept the object writers honest: an unsupported
  relocation kind, a common symbol on Mach-O, a too-long section name — each raises rather than emitting a subtly
  wrong object.
- **The `Arch` enum** is the single discriminator shared by both object formats and the linker; the per-arch
  specifics (machine id, reloc maps, cpu type) live in small `targets.py` modules.

## Next

Stage G: the gas-dialect text frontend that consumes pyqbe's output verbatim, building a Module — at which point the
entire qbe corpus becomes a pyasm workload (assemble every `.ssa`'s emitted text to an object, diff against the
system assemblers, and for amd64-linux link against the embedded C drivers and run). Then disassembly tooling (H),
atomics (I), and hardening (J).
