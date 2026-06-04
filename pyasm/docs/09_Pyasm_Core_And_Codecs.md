# 09 — Log: pyasm Core + arm64/amd64 Codecs

*Covers: the arch-neutral core (stage A), and the arm64 and amd64 instruction codecs (stages B and C) — registers,
operands, the declarative spec tables, and the three codecs (encode / decode / print) per arch, validated against
llvm-mc and the GNU assembler.*

## Where we are

`pyasm` now encodes, decodes, and prints arm64 and amd64 instructions covering the (py)qbe-emitted subset, and every
spec is proven byte-for-byte against external assemblers. Concretely:

- **arm64**: a 994-line-deduped operand sweep (every spec × representative operands) encodes byte-identically to
  `llvm-mc -triple=aarch64`, decodes-and-re-encodes to the same bytes, and our decoded text re-assembled through
  llvm-mc reproduces the original bytes (llvm judges our alias renderings). Symbolic forms (bl/b/adrp/:lo12:/GOT/...)
  match `llvm-mc -filetype=obj` section bytes for **both** ELF and Mach-O dialects. A separate cross-check confirms
  the GNU `aarch64-linux-gnu-as` agrees.
- **amd64**: a **4951-instruction** sweep (the bigger inventory × the rsp/rbp/r12/r13/rex corner registers ×
  immediate boundaries × addressing modes) encodes byte-identically to `llvm-mc -triple=x86_64`, **and** to native
  `x86_64-linux-gnu-as` — the two agree with us across the entire sweep. Decode round-trips, and symbolic forms
  (call/jmp/jcc, rip-relative `sym(%rip)`, `@gotpcrel`) match llvm's object bytes with the correct relocation kinds
  and x86 pc-relative addends.

`make check` (flake8 / ruff ALL / mypy) is green across 105 source files; 53 pyasm tests pass in ~1s.

## The central design, realized

The plan's "one structured instruction, three codecs off one spec table" held up. Each arch has an immutable
`*Instruction` (mnemonic + typed operand tuple) and a **declarative spec table** that both the encoder (walk forward)
and decoder (walk backward, via a reverse index) consume. Correctness is established by differential sweeps, never by
trusting the transcription — the same discipline that carried pyqbe, now pointed at llvm-mc instead of the C compiler.

The two arches needed materially different field models, which is the interesting part.

### arm64: fixed-width words, fields own bits

A 32-bit word is clean: each spec is `(mnemonic, operand fields, fixed bits, auto-computed mask)`. An
`Arm64OperandField` owns a slice of the word and knows three things — `matches` (drive encode-time form selection),
`encode` (operand → bits, optionally a relocation), `decode` (bits → operand). The spec's fixed-bit mask is *derived*
by subtracting every field's `bit_mask` from `0xffffffff`, so any bit no field claims must match the fixed pattern
exactly — unallocated encodings fail closed for free.

**Aliases are ordinary rows.** `cmp` is `subs` to the zero register, `mov` (register) is `orr` from zr, `lsl #n` is a
`ubfm`, `cset` is `csinc` with an inverted condition, `mul` is `madd` with the zero addend, the sign/zero extensions
are bitfield moves. Each is a normal spec that pins the extra bits and carries a higher decode `priority`, so the
decoder renders the preferred alias exactly as reference disassemblers do — one table, both directions. The encoder
picks the first form whose mnemonic and operand *values* match (in table order), so a plain `mov x0, x1` encodes as
`orr` while `mov sp, x0` (either side SP) takes the `add #0` form.

The two genuinely tricky pieces, both heavily unit-tested:
- **Logical (bitmask) immediates.** The `N:immr:imms` encoding of rotated runs of ones. An exhaustive test decodes
  all 8192 field values, confirms each re-encodes canonically and round-trips, and checks the distinct-value counts
  (1302 at 32-bit, 5334 at 64-bit) against the known arm64 figures.
- **The `mov` wide-immediate alias.** `mov xN, #imm` collapses to a single `movz`/`movn` when the value is a 16-bit
  chunk (or its inverse) at a 16-aligned shift; the `MoveWidePreferred` predicate decides whether an `orr`-immediate
  encoding should *not* render as `mov`. Both are implemented and exercised by the sweep.

SP-vs-XZR is made unrepresentable-to-confuse: they are distinct register objects that both encode as number 31, and
each `RegField` declares which of the two it accepts (`alt31`), so passing the wrong one raises.

### amd64: variable length, roles bridge structure

x86 fields are *structural*, not positional (ModRM.reg vs the r/m slot vs an immediate vs the opcode register vs a
branch displacement), so the model is different: a spec (`Amd64Encoding`) carries legacy prefixes, a rex.w flag,
opcode bytes (with the `0x0f` escape folded in), an optional ModRM `/digit`, optional fixed trailing bytes, and a
tuple of **operand roles** in AT&T source order. Each role bridges a Python operand and the structural fields
(`RegRole`/`RmRole`/`OpRegRole`/`ImmRole`/`RelRole`/`AccRole`/`FixedRegRole`/`FixedImmRole`). The encoder fills the
fields then assembles bytes; the decoder parses bytes into fields then asks the roles to rebuild operands.

The ModRM/SIB/displacement machinery — where rsp/rbp/r12/r13 hide their special cases (SIB-forced bases,
disp8-forced bases, the no-base disp32 forms, rip-relative) — lives in one `addressing.py` for both directions, since
that shared special-case knowledge is exactly where bugs hide. The sweep deliberately includes all four corner
registers plus rex.r/rex.b-extending high registers and index-only addressing.

**Form selection = llvm's canonical choices**, encoded as table order + priority:
- reg-reg arithmetic uses the MR (store) form, matching llvm;
- small immediates take the sign-extended imm8 form (`83 /digit`), `$imm32` into the accumulator takes the no-ModRM
  `05`/`2d`/... shortcut, everything else the generic `81 /digit`;
- `movq $5,%rax` is the `C7` imm32 form while `movabsq` / wide immediates take `B8+rd`;
- `movq` to/from memory uses the dedicated xmm/m64 opcodes (`F3 0F 7E` load, `66 0F D6` store), not the GPR movd/movq
  path.

These were *discovered*, not guessed: the first sweep run surfaced each divergence against llvm and the table was
corrected until byte-identical. The clean ones (the `endbr64` fixed-`FA`-tail, SSE mandatory prefixes belonging
before REX not in the opcode) fell out the same way.

**Operand-size-aware immediates.** An `ImmRole` knows the instruction's operand size; the source value is taken modulo
2**opsize so signed and unsigned spellings of the same bit pattern are both accepted, and the field matches when that
wrapped value fits (e.g. `movq $0xffffffffffffffff` is the sign-extended imm32 `C7` form, as gas/llvm do). qbe emits
signed immediates so this rarely bites in practice, but it is the correct, fail-closed behavior.

High-byte legacy registers (`ah`/`ch`/`dh`/`bh`) are omitted entirely — unrepresentable — so the rex-byte ambiguity
cannot arise; `spl`/`bpl`/`sil`/`dil` carry a `needs_rex` flag that forces a REX prefix.

## Relocations: the lingua franca, established early

The operand-level `SymbolRef` (name + addend + modifier) and the per-arch `RelocationKind` enums are in place, and the
encoders already emit `Relocation` records for every symbolic operand — branch targets, arm64 page/page-off/GOT
sequences, amd64 rip-relative and `@gotpcrel`. The x86 pc-relative addend convention (stored addend = symbol addend −
4 − trailing-immediate-bytes) is implemented and validated against llvm's object output. Nothing resolves these yet;
that is the in-memory linker (stage D) and the object writers (stages E/F). But the contract — *instruction +
relocation, who resolves it is the only question* — is real now, which is what makes the JIT path and the object path
the same path.

TLS modifiers exist in the `SymbolRefModifier` enum only to be recognized and rejected; nothing encodes them.

## The oracle harness

`pyasm/tests/tools/` drives the external assemblers as subprocesses, skipping cleanly when absent:
- `llvmmc.py` — the all-targets `llvm-mc`: per-line `-show-encoding` (parsed into bytes), whole-object
  `-filetype=obj` (for symbolic/relocation tests), and `-disassemble`, plus `llvm-objdump -s` section extraction.
- `gnuas.py` — native and cross `*-as`, the cross-check oracle.
- `probes.py` — tool discovery + pytest skip.

Sweep tests generate operand samples per field/role, dedupe by printed text, and batch the whole corpus through one
subprocess invocation (not per-instruction). Every spec lands with its sweep; an untested form does not merge.

## Package shape so far

```
pyasm/
  errors.py bits.py labels.py relocations.py fragments.py buffers.py     # stage A core
  sections.py symbols.py modules.py dialects.py
  arm64/  registers operands immediates fields specs encoding decoding printing
  amd64/  registers operands addressing forms specs encoding decoding printing relocationkinds
  tests/  tools/ (llvmmc, gnuas, probes) + core tests
```

## Next

Stage D: the fluent assemblers (`Arm64Assembler`/`Amd64Assembler` — mnemonic methods over the encoders, the
register-constant mixin, label binding with branch relaxation on amd64, the `mov`-wide / address-materialization
conveniences) and `linking.py`, the in-memory relocation resolver — which unlocks the mmap+ctypes "actually jump into
assembled code and back" test on native amd64, and the qemu no-libc smoke path on arm64. Then the ELF and Mach-O
object writers/readers (E/F), the gas-dialect text frontend + qbe-corpus integration (G), disassembly tooling (H),
atomics (I), and hardening (J).
