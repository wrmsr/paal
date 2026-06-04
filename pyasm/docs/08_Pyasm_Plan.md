# 08 — Plan: pyasm, a Pure-Python Assembly Toolbox

This is the design and execution plan for `pyasm`: a pure-Python, zero-dependency assembler, disassembler, and
object-file toolbox for amd64 and arm64 (rv64 later), targeting Linux (ELF) and Darwin (Mach-O) as peers. It is a new
codebase — *not* a C translation — and unlike `pyqbe` it follows CODESTYLE fully: pretty Pythonic names, noun modules,
immutable dataclasses, composition, no module-global mutable state.

## 0. Mission and constraints

**What it is for.** The real external goal is a JIT for general-purpose ("applicationy", non-mathy) Python code,
targeting *free-threaded* CPython runtimes only. `pyasm` is the JIT's assembly layer, built to be embedded as an
open subpackage of that codebase. The deliverable here, though, is deliberately *more* than the JIT needs: full
relocatable object-file emission, because `.o` files that gcc/clang can link are invaluable for testing,
disassembling, analysis, and storage — and a toolbox that can produce a correct `.o` can trivially serve a JIT.

**The non-negotiables, as agreed:**

1. **Iron curtain from pyqbe.** `pyasm` never imports `pyqbe` (tests may *invoke* it as a subprocess to obtain
   text). The integration contract is textual: pyqbe emits gas-dialect assembly text; pyasm can consume exactly that
   dialect. The instruction inventory is chosen so that everything pyqbe emits (plus near-term JIT needs) is covered,
   and the internal structure leaves a clean seam for eventual fusion — but nothing is shaped *like* pyqbe's C-mirror
   internals.
2. **Fail closed, always.** Every immediate is range/encodability-checked, every decoder match is exact, every
   object-format field outside the supported subset raises. No silent truncation, no "hope it's fine" fallthrough.
   (This is the opposite philosophy from pyqbe's deliberate C-quirk reproduction — pyasm is freed from C.)
3. **Subset only, forever-ish.** Support what (py)qbe emits + what the JIT will reasonably need. No privileged/IO
   instructions, no AVX-512, no arcana. The object writers/readers likewise know only the handful of sections,
   symbol shapes, and relocations the subset needs — and explode on anything else.
4. **Atomics are first-class roadmap.** Free-threaded CPython is the only deployment target; the JIT will eventually
   do the refcount dance itself. v1 ships a starter set (amd64 `lock`-prefixed RMW family; arm64 acquire/release +
   exclusives + LSE) and the encoding model is built so memory-order/size variants are cheap rows, not new machinery.
5. **TLS is punted indefinitely.** Thread-locals are handed to jitted code externally. The reloc vocabulary keeps
   names for the TLS concepts so the text parser can *recognize and reject* them explicitly.
6. **Canonical encodings = whatever llvm-mc 18 emits.** It is the always-present, all-targets oracle in this sandbox.
   gas (native + the now-installed cross binutils) is the cross-check; where gas and llvm-mc diverge we match llvm-mc.
7. **Pure Python 3.14 stdlib only** (pytest for tests). `make check` (flake8/ruff/mypy) stays green throughout.
8. Style: `from ._utils import check` instead of asserts; `._utils.abstract.Abstract` instead of `abc.ABC`; frozen
   dataclasses; long explicit type names, terse variables (`asm = Arm64Assembler()`); register constants exposed as
   classvars on the assemblers via a mixin (`asm.stp(asm.X29, asm.X30, ...)`), as in the usage example.

## 1. The central design: one `Instruction`, three codecs

The requirement "a disassembler using the same core" forces the architecture. The central currency is a structured
**`Instruction`** value (per-arch frozen dataclass: mnemonic + typed operands). Everything else is a codec around it:

```
                  ┌─ encode ──→ bytes + relocation requests     (the assembler core)
   Instruction ───┼─ decode ←── bytes                           (the disassembler core)
                  └─ format ──→ canonical gas-dialect text      (printer; also the oracle transport)
```

Both encode and decode are driven by **one declarative spec table per arch**. A spec describes an instruction form's
encoding exactly once; the encoder walks it forward, the decoder matches it backward (via precomputed lookup indexes),
and a sweep test proves every spec against llvm-mc. Correctness comes from differential testing, not from trusting
transcription — the same discipline that carried pyqbe.

Sources of `Instruction`s (all converge on the same encode path):

- the **fluent assembler** (JIT usage): mnemonic methods constructing instructions programmatically;
- the **text frontend** (pyqbe usage): parsing gas-dialect `.s` text;
- the **decoder** (debugging usage): disassembling bytes back into instructions.

The printer's output must itself be accepted by gas and llvm-mc — it is simultaneously the human-facing disassembly
syntax and the byte-differential transport. amd64 prints AT&T with width-suffixed mnemonics (pyqbe's dialect, gas's
default); arm64 has only one syntax. A consequence we get for free: `gas(print(decode(bytes))) == bytes` becomes a
testable round-trip property.

### 1.1 Relocations are the lingua franca

Look at what pyqbe's *text* is actually doing: `callq fcb`, `leaq sym@tpoff`, `adrp x0, sym@page`,
`add x0, x0, #:lo12:sym`, `ldr x0, [x0, :got_lo12:sym]`, `$.Lfp7(%rip)`. Each is an instruction plus a relocation that
gas currently computes. A JIT and an object writer need the *same* information — they differ only in who resolves it
and when (linker at link time vs. us at map time). So:

- The encoder, upon meeting a symbolic operand, emits the instruction with the field zeroed (or addend-carrying) plus
  a **`Relocation`** record: `(offset, kind, target, addend)`.
- `kind` is a per-arch enum of *concepts*: amd64 `PC32`, `PLT32`, `GOTPCREL_LOAD`, `ABS64`, `ABS32`, `ABS32S`; arm64
  `CALL26`, `JUMP26`, `ADR_PAGE21`, `ADD_LO12`, `LDST_LO12` (sized), `GOT_PAGE21`, `GOT_LO12`, `ABS64`. (TLS kinds
  exist in name only and fail at encode time.)
- `target` is either a named `Symbol` or a `(section, offset)` pair — local data like float pools relocates against
  the *section*, not a name. Both forms are first-class from day one.
- Each object writer maps kind → concrete format encoding (`R_X86_64_PLT32` / `X86_64_RELOC_BRANCH`;
  `R_AARCH64_ADR_PREL_PG_HI21` / `ARM64_RELOC_PAGE21` + `ADDEND` pairing...).
- A small **`linking`** module resolves the same kinds in memory given a symbol→address map — the JIT seam, and the
  vehicle for the mmap/ctypes "actually jump into it" test.

### 1.2 The layer stack

```
  fluent assemblers (Amd64Assembler / Arm64Assembler: mnemonic methods, labels, reg consts)
  text frontend     (gas-dialect parser: directives + per-arch operand grammars)
        │ produce
  Instruction + operand model (per arch)          ←──── decoder (bytes → Instruction)
        │ encode                                            │ feeds
  CodeBuffer / Fragment (bytes, label fixups+relax, relocations, alignment)
        │ assemble into
  Module model (sections, symbols, relocations — arch-neutral)
        │ consumed by
  ELF writer/reader • Mach-O writer/reader • in-memory resolver (JIT seam) • disasm listings
```

## 2. Per-arch design

### 2.1 Registers and operands

Width views are **distinct frozen objects with their honest per-arch names** — no unified-alias nonsense:

- amd64: `Rax/Eax/Ax/Al`-style? No — constants named exactly `RAX, EAX, AX, AL, R8, R8D, R8W, R8B, ..., XMM0..XMM15`,
  each a `Amd64Register` carrying width class and encoding number. High-byte legacy regs (`AH`...) are *omitted
  entirely* (fail closed). `RIP` exists only as a memory-base pseudo.
- arm64: `X0..X30, W0..W30, SP, WSP, XZR, WZR, D0..D31, S0..S31, Q0..Q31`. SP and XZR are distinct objects even
  though both encode as 31 — each spec field declares which interpretation it accepts, and passing the wrong one
  raises (the classic arm64 trap, made unrepresentable).

Memory operands per arch: amd64 `Amd64Memory(base?, index?, scale, disp, rip_relative?)` (no segment overrides — TLS
is punted); arm64 distinct forms for unsigned-scaled offset `[xN, #imm]`, pre-index `[xN, #imm]!`, post-index
`[xN], #imm` (allowed only where the ISA allows them). Plus `Immediate`, `LabelRef`, `SymbolRef`, `SectionRef`.

### 2.2 arm64 encoding model

Fixed 32-bit words. Each spec: `(mnemonic, operand signature, match-mask/match-bits, field placements)`. Encode = OR
fields into bits; decode = match `word & mask == bits`, extract fields (lookup pre-indexed by top-level bit slices).

The interesting parts, planned explicitly:

- **Aliases.** Much of what qbe's text uses *is* an alias: `lsl/lsr/asr` imm are `UBFM/SBFM`; `cmp` is `SUBS xzr`;
  `cmn` is `ADDS xzr`; `mov reg` is `ORR ...,xzr,...`; `mov sp` is `ADD #0`; `neg` is `SUB from xzr`; `mul` is
  `MADD xzr`; `cset` is `CSINC` with inverted cond; `sxtb/uxth/...` are bitfield forms. Aliases are declared in the
  spec table with their preferring-conditions, so the assembler accepts alias mnemonics and the decoder renders the
  preferred alias (matching standard disassemblers) — one table, both directions.
- **Immediates.** Dedicated, heavily-tested encoders: logical-immediate bitmask patterns (`N:immr:imms`), arithmetic
  `imm12` (+ optional `lsl #12`), `movz/movn/movk` materialization chains (the fluent layer's wide-`mov`
  convenience), scaled load/store offsets (by access size), `imm7` pair offsets, branch ranges (`±128 MiB` for
  `b/bl`, `±1 MiB` for `b.cond/cbz`, fail closed — no veneers in v1).
- **Inventory** (from pyqbe's `_OMAP` + special-case emitters + prologue/epilogue + JIT needs): `add/sub` (reg, imm),
  `adds/subs` via `cmp/cmn`, `neg`, `and/orr/eor` (reg, bitmask-imm), `asr/lsr/lsl` (reg, imm), `mul`, `msub`,
  `sdiv/udiv`, `movz/movn/movk/mov`, `ldr/str` (x/w/s/d/q, scaled-offset), `ldrb/ldrh/ldrsb/ldrsh/ldrsw`,
  `strb/strh`, `ldp/stp` (pre/post/offset), `ldur`-class only if the corpus demands, `sxtb/sxth/sxtw/uxtb/uxth`,
  `fadd/fsub/fmul/fdiv/fneg`, `fcvt`, `fcvtzs/fcvtzu`, `scvtf/ucvtf`, `fmov` (reg-reg, fp↔gp), `fcmpe`, `cmp/cmn`,
  `cset`, `csel` (JIT), `b`, `b.<cond>`, `cbz/cbnz` (JIT), `tbz/tbnz` (JIT), `bl`, `blr`, `br`, `ret`, `adrp`,
  `adr` (maybe), `brk`, `hint/nop/bti`, `mrs` (recognized, rejected: TLS).
  **Atomics v1:** `ldar/ldarb`, `stlr/stlrb`, `ldaxr/stlxr`, `ldxr/stxr`, `dmb` (ish/ishld/ishst), LSE `casal`,
  `swpal`, `ldaddal` (+ relaxed/acq/rel orderings as systematic rows where cheap).

### 2.3 amd64 encoding model

Variable length. Each spec: `(AT&T mnemonic, operand signature, encoding recipe)` where the recipe is: mandatory
prefixes (`66/F2/F3`, `lock` legality), REX policy (W; R/X/B computed from operands; mandatory-REX byte regs),
opcode bytes (with `0F` escapes), ModRM mode (`/r`, `/digit`, none, `+rd` register-in-opcode), immediate width,
implicit operands (`cl` shifts, `rax/rdx` for `div/idiv/cqto/cltd`). The decoder runs the canonical x86 walk —
prefix scan → opcode lookup → ModRM/SIB/disp/imm — through reverse indexes built from the same table (`/digit`
groups like `F7: /3 neg, /6 div, /7 idiv` and `FF: /2 call, /4 jmp, /6 push` disambiguate on modrm.reg).

Encoding-choice freedom (direction bits etc.) is resolved by canonicalizing on llvm-mc's output, verified by sweep.
ModRM/SIB corner cases get explicit dedicated tests: RSP/R12-base forcing SIB, RBP/R13-base forcing disp,
rip-relative, index≠RSP, disp8 vs disp32 selection.

**Inventory** (from `_OMAP` + `_emitins` specials + frame code + JIT): `add/sub/and/or/xor/cmp/test` (r/m,r r,r/m
imm,r/m), `imul` (2-op, 3-op-imm), `neg`, `mul/div/idiv` (unary group), `cqto/cltd`, `sar/shr/shl` (imm8, `%cl`),
`lea`, `mov` (all width suffixes, `movabsq`, imm-to-r/m, `$sym` absolute), `movs/movz` extensions
(`movsbl/movsbq/movswl/movswq/movslq/movzbl/movzbq/movzwl/movzwq`), `push/pop`, `leave`, `ret`, `call` (rel32,
`*%reg`), `jmp` (rel8/rel32, label), `j<cc>` (the 12+ qbe condition spellings), `set<cc>`, `cmov<cc>`, `xchg`,
`ud2`, `endbr64`, `nop` (multi-byte forms for alignment fill); SSE2 scalar: `movss/movsd`, `movaps`,
`adds[sd]/subs[sd]/muls[sd]/divs[sd]`, `ucomis[sd]`, `cvtss2sd/cvtsd2ss/cvttss2si/cvttsd2si/cvtsi2ss/cvtsi2sd`
(+`q` variants), `movq` gp↔xmm, `xorps/xorpd`, `pxor` (only if corpus/jit demands).
**Atomics v1:** `lock` prefix on `add/sub/and/or/xor/xadd/cmpxchg` (b/w/l/q), `xchg` (implicitly locked),
`mfence`, `pause`. (`cmpxchg16b` deferred until the JIT asks.)

### 2.4 Branch fixups and relaxation

`CodeBuffer` supports labels with forward references. arm64: fixed-width, fixups are pure field patches with range
checks. amd64: `jmp/j<cc>` to in-buffer labels participate in standard **rel8/rel32 relaxation** (iterate-to-fixpoint
shrinking, as gas and llvm-mc do) — required for whole-`.s` byte-identity against the system assemblers, and it's
what we want for JIT code quality anyway. Alignment padding uses the canonical multi-byte NOP sequences on amd64
(matching llvm-mc's fill), NOP words on arm64, zeros in data sections.

## 3. The Module model and object formats

`Module` is the arch-neutral meeting point: an ordered set of `Section`s (a *closed* kind set: text/data/rodata/bss,
plus alignment and contents-or-zerofill-size), `Symbol`s (name verbatim — no automatic underscore decoration
anywhere; binding local/global; defined→(section, offset, size, kind func/object) or undefined), and per-section
`Relocation` lists. Anything outside this shape is unrepresentable. Symbol names arrive pre-decorated (qbe's apple
targets already emit `_main`; JIT users say what they mean).

### 3.1 ELF64 relocatable writer/reader (Linux, gcc & clang)

`ET_REL` for `EM_X86_64`/`EM_AARCH64` (`EM_RISCV` later): ELF header; `.text/.data/.rodata` PROGBITS, `.bss` NOBITS
with the right flags; `.rela.X` with `Elf64_Rela` explicit-addend entries; `.symtab` (null entry, section symbols
for section-relative relocs, locals first, `sh_info` = first global), `.strtab`, `.shstrtab`; plus an empty
`.note.GNU-stack` (avoids execstack warnings from modern linkers). Reloc kind mapping (final numbers verified
against llvm-mc output at impl time, not trusted from this doc): amd64 `PC32→R_X86_64_PC32`, `PLT32→R_X86_64_PLT32`,
`GOTPCREL_LOAD→R_X86_64_REX_GOTPCRELX`, `ABS64→R_X86_64_64`, etc.; arm64 `CALL26→R_AARCH64_CALL26`,
`ADR_PAGE21→R_AARCH64_ADR_PREL_PG_HI21`, `ADD_LO12→R_AARCH64_ADD_ABS_LO12_NC`, sized `LDST_LO12→R_AARCH64_LDSTn_ABS_LO12_NC`,
`GOT_PAGE21/GOT_LO12→R_AARCH64_ADR_GOT_PAGE/LD64_GOT_LO12_NC`, `ABS64→R_AARCH64_ABS64`.

The **reader** parses exactly the subset the writer emits (plus what gas/llvm-mc produce for the same input —
superset tolerance only where observed and understood, e.g. `.comment` sections are skipped *by name*, never
silently by default). Unknown section types/flags/reloc types → raise. The reader exists for differential tests and
for the disassembly tooling ("read any qbe-ish `.o`, dump annotated listing").

### 3.2 Mach-O relocatable writer/reader (Darwin, clang/ld64)

`MH_OBJECT` + `MH_SUBSECTIONS_VIA_SYMBOLS` for `CPU_TYPE_X86_64`/`CPU_TYPE_ARM64`: one anonymous `LC_SEGMENT_64`
holding `__TEXT,__text` (pure+some-instructions attrs), `__DATA,__data`, `__DATA,__bss` (`S_ZEROFILL`),
`__TEXT,__const` (rodata); `LC_BUILD_VERSION` (platform=macos, minos configurable, default 11.0 — first
arm64 macOS, maximally compatible, and irrelevant detail for our minimal use); `LC_SYMTAB` (`nlist_64`s grouped
locals/extdef/undef) + `LC_DYSYMTAB` (the three index ranges). Relocations are the fiddly bit, scoped precisely:
arm64 uses `ARM64_RELOC_BRANCH26/PAGE21/PAGEOFF12/GOT_LOAD_PAGE21/GOT_LOAD_PAGEOFF12/UNSIGNED` with explicit
`ARM64_RELOC_ADDEND` pair-entries; x86_64 uses `X86_64_RELOC_BRANCH/SIGNED(_1/_2/_4)/GOT_LOAD/UNSIGNED` with
addends embedded in the instruction stream. We cannot run darwin binaries here — validation is structural:
byte/struct-level comparison against `llvm-mc -triple=*-apple-macosx -filetype=obj` of identical input, plus
`llvm-objdump`/`llvm-readobj` cross-reads. (The user's macOS 15 machine is the eventual live check.)

### 3.3 In-memory linking (the JIT seam)

`linking` resolves a `Module` (or single `Fragment`) into flat memory: lay out sections, apply each relocation kind
given `symbol → address`. GOT-flavored kinds resolve by materializing a tiny synthetic got-table in the data blob
(or are simply rejected in v1 if unused by JIT-style code — decided at impl by what the corpus needs). This module
is deliberately small; the real JIT owns memory management and W^X. Tests use it to mmap+mprotect+ctypes-call real
assembled functions on native amd64 — proving the 99% use case with zero mocks. arm64 equivalents run as linked
no-libc executables under qemu (below).

## 4. The text frontend (the pyqbe bridge)

A parser for the gas dialect **exactly as pyqbe emits it** — nothing more:

- Directives: `.text/.data/.bss`, `.section name[,"flags"[,@type]]` (recognized: the exact section spellings qbe
  emits for ELF and Mach-O targets, including `__TEXT,__literal4/8` and `.note.GNU-stack`; anything else → error),
  `.globl`, `.balign/.p2align`, `.byte/.short/.int/.quad` (ints, `sym+off`), `.ascii`, `.fill n,1,0`,
  `.comm name,size[,align]`, `.type/.size` (ELF), `.file/.loc` (parsed and consciously dropped — debug info is out
  of scope), label definitions (`name:`, `.Lbb3:`, quoted names rejected until needed).
- Instructions: per-arch operand grammars — amd64 AT&T (`$imm`, `%reg`, `disp(base,index,scale)`, `sym(%rip)`,
  `sym@plt`, `*%reg`) and arm64 (`#imm`, `[xN, #off]!`-family, `sym@page/@pageoff/:lo12:/:got:/:got_lo12:`,
  condition suffixes). Relocation operators map to the same reloc kinds the fluent path uses. TLS operators
  (`@tpoff`, `@tlvppage`, `:tprel_*:`...) are *recognized and rejected* with a precise error.
- Output: a `Module` — after which everything (object writing, linking, disassembly) is the shared pipeline.

This parser is the temporary stand-in for the eventual fusion (pyqbe emitting `Instruction`s directly); it's also
what makes the **entire qbe corpus a pyasm workload in v1** without touching pyqbe.

## 5. Disassembly tooling

Above the per-arch decoders: linear-sweep disassembly of a buffer/section into `Instruction`s with addresses and raw
bytes; symbolization hooks (address→name mapping — exactly what the JIT's debug output wants); reloc-site annotation
when disassembling a `Module`/object file; listing formatter (`addr: bytes  mnemonic operands  comment`) using each
arch's assembler comment syntax so listings stay reassemblable modulo the annotations. Decode failures raise by
default; an explicit opt-in "forensic" mode renders unknown words as data directives without pretending to decode.
CLI affordance (`python -m pyasm ...`) for "dump this .o" since frictionless debugging is the point.

## 6. Testing strategy

The sandbox oracle inventory (probed, working): native gcc 13/clang 18/gas/objdump/readelf; **llvm-mc 18 all-targets**
(assemble + disassemble + `-filetype=obj` for ELF *and* Mach-O, all our triples); cross binutils
(`aarch64-/riscv64-linux-gnu-{as,ld,objdump}`); `qemu-aarch64/-riscv64` user-mode; capstone `cstool`; `lld`.
Verified end-to-end: arm64 no-libc `.s → cross-as → cross-ld → qemu` runs. No cross libc — so corpus C drivers
execute natively on amd64 only (cross corpus validation stays at byte/structural level; matches pyqbe's own posture).

Layers, cheap→expensive, all mock-free:

1. **Unit**: immediate encoders (arm64 logical-imm against exhaustive/known tables, imm12, scaled offsets;
   amd64 ModRM/SIB corner matrix), buffer fixups/relaxation, reloc records, module invariants.
2. **Encoding differential** (the workhorse): for every spec, sweep operand combinations (registers incl. the weird
   encodings — RSP/RBP/R12/R13/SP/XZR —, immediate boundary values, disp widths), print canonical text, batch through
   `llvm-mc -show-encoding`, compare bytes. Cross-check subsets through native/cross gas. Every spec row lands with
   its sweep — untested specs don't merge.
3. **Decoding differential + round-trips**: `decode(encode(i)) == i` structurally for all sweeps;
   our decode vs `llvm-mc -disassemble` and `cstool` (structural comparison, normalized); `gas(print(decode(b))) == b`.
4. **Object level**: write `.o` → parse with our reader + validate against `readelf/llvm-readobj`; compare
   structurally against `llvm-mc -filetype=obj` objects for identical input (ELF and Mach-O, both arches);
   **link with gcc and clang and run** (native amd64); link with cross-`ld` and **run under qemu** (arm64 no-libc
   smoke programs written via the fluent API, syscall-only).
5. **JIT-proof**: fluent-assemble → in-memory resolve → `mmap(PROT_EXEC)` → `ctypes` call → assert results
   (native amd64; the arm64 equivalent is the qemu smoke path).
6. **Corpus integration** (v1 endgame): for every `qbe/test/*.ssa` × all six pyqbe targets — pyqbe (subprocess) →
   `.s` text → pyasm text frontend → `Module` → `.o`; byte/structural-compare `.text/.data/relocs/symbols` against
   the system assembler's `.o` of the same text (cross-as for linux-arm64, llvm-mc for darwin flavors); then for
   amd64-linux, link against the test's embedded C driver and execute with expected-output comparison — the full
   `tools/test.sh` experience with **no gas in the loop**.

Process mirrors pyqbe: `make check` green at every commit; tests parallelizable; subprocess batching for oracle calls
(one llvm-mc invocation per sweep file, not per instruction — but per the brief, spawning costs are acceptable).

## 7. Package layout

Noun modules, small files, deep-ish nesting, `_utils` for the provided helpers (`check`, `Abstract`):

```
pyasm/
  __init__.py
  _utils/                # provided: check.py, abstract.py
  errors.py              # PyasmError → EncodingError, DecodingError, AsmParseError, RelocationError,
                         #   ObjectFormatError, UnsupportedFeatureError (the fail-closed workhorse)
  bits.py                # sign-extension, fits-in-N, alignment helpers
  labels.py              # Label handles
  relocs.py              # Relocation record, target forms (symbol vs section+addend)
  buffers.py             # CodeBuffer: bytes, label binding, fixups, relaxation hooks, alignment fill
  frags.py               # Fragment: bytes + relocations + label offsets
  sections.py            # Section kinds + Section
  symbols.py             # Symbol
  modules.py             # Module (the meeting point)
  linking.py             # in-memory layout + relocation resolution (the JIT seam)
  amd64/
    registers.py         # Amd64Register + all width-view constants + Amd64Registers consts-mixin
    operands.py          # Amd64Memory, operand union types
    insts.py             # Amd64Instruction
    specs.py             # the declarative encoding table (+ atomics rows)
    encoding.py          # spec walker: Instruction → bytes (+ reloc requests)
    decoding.py          # prefix/opcode/modrm walk through reverse indexes
    printing.py          # AT&T canonical text
    parsing.py           # AT&T operand/instruction text parser
    assembler.py         # Amd64Assembler(Amd64Registers): mnemonic methods, conveniences
  arm64/
    registers.py operands.py insts.py specs.py immediates.py
    encoding.py decoding.py printing.py parsing.py assembler.py     # same shape; immediates.py: logimm/imm12/movchains
  text/
    lexing.py            # line/token model for the gas dialect
    directives.py        # directive table + handlers
    parsing.py           # drives per-arch parsers, builds a Module
  objfmts/
    elf/    consts.py structs.py writing.py reading.py
    macho/  consts.py structs.py writing.py reading.py
  disasm/
    sweeps.py listings.py    # linear sweep, symbolization, listing format
  __main__.py            # the 'dump this .o' / disassemble CLI
  tests/
    tools/               # oracle harnesses: llvm-mc/gas/qemu/cstool drivers, probing+skip logic
    ...                  # per-layer test modules
```

(rv64/ arrives later as a sibling of amd64/arm64 — the per-arch module shape *is* the plug-in seam.)

## 8. Fluent API sketch (for flavor, not contract)

```python
asm = Arm64Assembler()
loop = asm.label()                    # anonymous handles; named also fine
asm.stp(asm.X29, asm.X30, asm.pre(asm.SP, -16))
asm.mov(asm.X2, 42)                   # alias/materialization resolution, fail-closed
asm.bl(asm.sym('load_fast_newref'))   # → CALL26 relocation
asm.cbz(asm.X0, loop)
asm.ldp(asm.X29, asm.X30, asm.post(asm.SP, 16))
asm.ret()
frag = asm.finish()                   # Fragment: bytes + relocs + labels

m = Module()
m.text.place('my_func', frag, global_=True)
blob = ElfWriter(arch=ARM64).write(m)            # or MachoWriter(...), or
code = resolve_fragment(frag, symbols={...})     # JIT path
```

One method = one machine instruction; multi-instruction conveniences exist but are *named* as such (`mov` with a wide
immediate is the assembler-alias exception, resolving to `movz/movn/movk` chains exactly like real assemblers do).
amd64 methods are the AT&T-suffixed spellings (`asm.addq(...)`, `asm.movl(...)`, `asm.cmovnzq(...)`) — the
condition-code families (`j<cc>/set<cc>/cmov<cc>`) are spelled out (generated-then-committed source, greppable and
mypy-visible).

## 9. Stage sequence

Each stage ends testable; later stages consume earlier ones. Commits at meaningful boundaries; running narrative in
`docs/09+`; `make check` green throughout.

| # | Stage | Contents | Validation |
|---|-------|----------|------------|
| A | Core scaffolding | errors, bits, labels, buffers, frags, relocs, sections/symbols/modules | unit tests |
| B | arm64 | registers/operands/immediates/specs/encoding/decoding/printing + aliases | llvm-mc sweep differential (encode+decode), logimm exhaustives, cross-gas cross-check |
| C | amd64 | same + prefix/REX/ModRM/SIB machinery, relaxation | llvm-mc sweeps, native-gas cross-check, ModRM corner matrix |
| D | Fluent assemblers + linking | mnemonic methods, label UX, materialization conveniences; in-memory resolver | **mmap/ctypes native JIT-proof test**; arm64 qemu no-libc smoke |
| E | ELF | writer + reader, reloc mapping | structural diff vs llvm-mc/gas objects; readelf cross-read; **link with gcc+clang & run**; cross-ld+qemu run |
| F | Mach-O | writer + reader, paired-addend relocs, build-version | structural diff vs llvm-mc darwin objects; llvm-objdump/readobj cross-reads |
| G | Text frontend | gas-dialect lexer/directives + per-arch instruction parsers → Module | **corpus integration**: all `.ssa` × 6 targets byte/structural vs system assemblers; amd64-linux corpus link-and-run with embedded drivers |
| H | Disassembly tooling | sweeps, symbolization, listings, CLI | objdump/cstool differentials; print-reassemble round-trips; listing snapshots |
| I | Atomics & completion pass | the v1 atomic sets both arches; any corpus/jit stragglers | sweeps as always; doc the expansion path |
| J | Hardening | fail-closed audit (every `raise` path exercised), README, perf sanity (corpus assembles in seconds), docs | full suite + `make check` green |

(B/C may interleave in practice; the corpus stage G is the moment the whole pipeline fuses and is the v1 milestone
gate. Atomics rows will likely land alongside B/C — stage I is the explicit completeness checkpoint.)

## 10. Risks and open eyes

- **amd64 decode ambiguity** is the fiddliest correctness surface (prefix interactions, /digit groups, disp8-vs-32
  canonicalization). Mitigation: the reverse index is *generated from the same specs* as the encoder, and the sweep
  differential covers decode too.
- **Mach-O reloc pairing/addend conventions** (`ARM64_RELOC_ADDEND`, `X86_64_RELOC_SIGNED_N`) are the most
  documentation-thin area; llvm-mc structural diffs are the ground truth, and we can't execute darwin output here —
  flagged for a live check on the user's machine when convenient.
- **Whole-file byte-identity vs gas** (corpus stage) may hit assembler-discretion deltas (nop fill patterns, jump
  relaxation edge cases). Policy: match llvm-mc; where gas differs, compare against llvm-mc's object instead and
  record the delta in the harness rather than weakening the oracle.
- **Scope creep via the corpus**: qbe's apple/win text contains a few constructs we've consciously excluded (TLS
  ops; win64 is *not* a target — `amd64_win` corpus text is simply out of scope for pyasm). The text frontend's
  job is to reject loudly, and the corpus harness marks those exact files/targets as expected-unsupported, visibly.
- **Performance**: pure-python encoding of the corpus must stay pleasant (seconds). Spec lookup tables are
  precomputed constants; no per-instruction subprocess anything; if needed, decode indexes are built lazily once.

## 11. Definition of done (v1)

- Both arches encode/decode/print/parse their full inventories, every spec proven by llvm-mc sweeps.
- ELF + Mach-O writers/readers produce/consume objects structurally identical to llvm-mc's for equivalent input;
  gcc- and clang-linked native executables from pyasm objects run correctly; qemu cross smoke passes.
- The qbe corpus, via pyqbe's text, assembles to objects matching the system assemblers on every supported
  (arch × format) cell, and the amd64-linux corpus links and runs against the embedded drivers.
- JIT-proof test (assemble→resolve→mmap→call) green; disassembly CLI useful on real objects; atomics starter set in;
  `make check` green; README + closing log written.
