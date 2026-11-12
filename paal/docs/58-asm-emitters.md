# 57. The asm emitters

*2026-11-12. Doc 56 took the IL text out of the normal path between paal and pyqbe. This takes out the other text, the
asm between pyqbe and pyasm. The text paths stay, whole and tested; the normal path writes no text at all.*

## Shape

pyqbe now imports pyasm, in its emit modules only. Beside each `emit.py` that pyasm can assemble is an `asmemit.py`:

- `arm64/asmemit.py` and `amd64/asmemit.py` subclass the text emitters (`_Arm64Emitfn`, `_Amd64SysvEmitfn`), so frame
  layout, slot offsets, the 2-address conversion, `_fixarg` and the `_OMAP` table walk are emit.py's own code. What is
  overridden is the output. `_emitf` reads the same templates - each compiled once to a mnemonic and operand specs -
  into `Arm64Assembler.emit` / `Amd64Assembler.emit` calls; what emit.py writes by hand (constants and addresses, the
  frame, calls, the jumps) is written as assembler calls. Blocks are assembler Labels, so jumps relax (amd64) and
  branches patch (arm64) as the text frontend's do, and amd64's `.p2align 4` ahead of a loop header is
  `asm.align(16)`.
- `asmemit.py` holds `AsmOut`: one assembler for every function of a compile, as the text frontend assembles the whole
  text section in one buffer, so padding, relaxation and offsets come out the same; data definitions and the float
  constants written straight into the module's sections; `finish()` gives the pyasm Module.

Every instruction is the one pyasm's text frontend reads from emit.py's line, already in the spelling it settles on:
`b.eq` for `beq`, a condition for `cset`'s operand, page modifiers on `adrp`/`add`, a width suffix on a bare `mov` /
`cmov` / `cvtsi2s*`, a call to a symbol through the PLT. There is no intermediate representation between pyqbe and
pyasm - the emitters call the assembler. emit.py is untouched, and with it the asm text's byte-for-byte match with qbe.

The Target grows one hook, `asmemitfn`, set where there is a pyasm emitter: arm64, arm64_apple, amd64_sysv,
amd64_apple. rv64 (pyasm has no rv64) and amd64_win (pyasm writes no PE objects) are text only. `Driver` takes a text
file or an `AsmOut`, one or the other, and never imports pyasm itself. Debug info and comments have no code and are
dropped; thread-local storage, which pyasm does not support either way, raises.

## paal's side

`records_to_code` is the normal in-process path: IL records to pyqbe's Builder, pyqbe's asm emitters to pyasm, the
module's .text out - no text anywhere. A worker is sent IL text (doc 54) and now assembles with the emitters too
(`qbe_to_code`), since the pyqbe-to-pyasm step runs inside it. The asm text is written when it is wanted - an asm dump -
or asked for: `via_text` sends a compile through both texts, the `il_text` and `asm_text` diagnostics one each.

## Tests

- `pyqbe/tests/test_asmemit.py`: the whole qbe corpus on all four targets, each file compiled both ways and linked with
  pyasm's in-memory linker at one base, externals at the same addresses. The images are byte-identical and every symbol
  the emitter defines sits where the text frontend put it. The modules differ by design - the text frontend resolves a
  call to a same-section local function in place where the emitter leaves a relocation, and makes a symbol of every
  label - and linking is what makes them comparable. GOT relocations, which the in-memory linker cannot apply, must be
  the same unapplied set on both sides.
- `tests/test_records.py`: every bench program, baseline and optimized, both arches - the emitters' code is the asm text
  path's, from records and from IL text.
- `test_compile_workers`: a worker's code (emitters) against the in-process asm text path's.

## Fixed along the way

- `_winabi_id0` had no default, so every amd64_win compile raised a `KeyError` (qbe's `static int id0` starts at 0):
  the 74 amd64_win target tests pass again.
- pyasm's text frontend could not read the form amd64 qbe uses to store a 64-bit constant to a stack slot, `movl $N,
  slot` then `movl $N>>32, 4+slot`. It now evaluates integer expressions in operands (gas's precedence, shifts binding
  tighter than addition; `text/expressions.py`) and takes a sized mov's immediate modulo its size, as gas and llvm-mc
  do. The emitter computes both halves itself.
- The corpus test found a third: on arm64 ELF qbe writes `add x0, x0, #:lo12:".Lfp0"`, and pyasm's `:lo12:` operator
  kept the quotes, relocating against an undefined symbol named `".Lfp0"` - quotes and all. pyasm's corpus test
  compares section bytes, not relocation targets, so it passed; a real link would have failed. The quotes are syntax
  now, as they already were everywhere else.

## Numbers

MIR to code, baseline-tier MIR of five large real functions:

| arch  | both texts | IL records, asm text (doc 56) | no text |
|-------|-----------:|------------------------------:|--------:|
| arm64 |    2613 ms |                       2440 ms | 2239 ms |
| amd64 |    2067 ms |                       1880 ms | 1723 ms |

8% off a compile, on top of doc 56's: 14-17% against the text-only path this started from.
