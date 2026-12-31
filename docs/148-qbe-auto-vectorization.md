# 148 - QBE Auto-Vectorization (SSE2 & NEON)

- **Date:** 2026-12-31
- **Interpreter / Hardware:** CPython 3.15.3t (`--disable-gil --with-lto --enable-optimizations`), Linux `amd64`.
- **Origin:** Resurrecting and adapting the C-QBE loop-vectorizer PoC in `x/vect/` (`vect.c`, `qbe-vect-poc.patch`,
  `qbe-vect-poc-tests/`) into modern `paal` (`paal/asm`, `paal/qbe`, `paal/tools/c`, and optionally `paal/hir`).

---

## 0. Roadmap & Scope

We are bringing this up incrementally, validating each layer end-to-end before moving on:

1. **Phase 1.1 (`paal/asm`, 64-bit lanes / 128-bit SSE2 & NEON):** Add baseline 128-bit SSE2 (`amd64`) and ARMv8.0 NEON
   (`arm64`) vector instructions, operands, encoding, decoding/disassembly, canonical printing, and text parsing to
   `paal/asm`, validated against `llvm-mc`, GNU `as`, disassembly round-trips, native `amd64` JIT execution, and
   `qemu-aarch64` execution.
2. **Phase 1.2 (`paal/qbe` vector class & codegen):** Add internal `KV` vector class (`vbytes = 16`, `CPU_CAP_BASELINE
   = 0`), `O.v*` vector ops, `spiller` / `stack/reuse_slots` 16-byte slot support, `coldsink` / `remat` / `arm64/pair`
   handling, and dual-path `emit.py` + `asmemit.py` (`via_text=True` byte-identical).
3. **Phase 1.3 (`paal/qbe/opt/vect.py` + `paal/tools/c` wiring):** Port `x/vect/vect.c` into `paal/qbe/opt/vect.py`
   behind `CompileOptions.vectorize` (default `False` to preserve upstream QBE goldens), wire into `paal/tools/c`, and
   port `t2.ssa` / `bench.ssa` differential & execution tests.
4. **Later phases (TBD):** Narrower element widths (`w`/`s`/`b`/`h`), `paal/hir` loop strip-mining + bounds-check
   hoisting, and optional wider ISAs (AVX2 via `cpu_caps`).

---

## 1. Phase 1.1 - `paal/asm` 64-Bit SSE2 & NEON Support

Added baseline 128-bit / 64-bit-lane SIMD support across the full `paal/asm` toolbox (encoding, decoding/disassembly,
canonical text printing, text parsing, fluent assemblers, ELF/Mach-O emission, and fail-closed guards).

### 1.1 `amd64` SSE2 (`paal/asm/arch/amd64/`)
- **`forms.py` & `decoding.py`:** Added `require_mod_reg: bool = False` decode guard on `Amd64Encoding` (mirroring
  `forbid_rex_b`) so register-only encodings like `movhlps` (`0f 12`), `movlhps` (`0f 16`), and `pslld`/`psllq`/`psrlq`
  (`66 0f 72/73`) fail closed on memory-mode ModRM bytes instead of misdecoding `movlps`/`movhps` or `#UD`. Tightened
  mandatory `0x66` decode matching (`state_mask = 0b1111`) so `0xf2`/`0xf3` prefixes cannot match `0x66`-only specs.
- **`specs.py` (`_add_sse`):**
  - 128-bit aligned & unaligned moves: `movups`, `movupd`, `movdqa`, `movdqu` (load + memory-dest store forms, alongside
    existing `movaps`/`movapd`).
  - Packed `f64` arithmetic & bitwise: `addpd`, `subpd`, `mulpd`, `divpd`, `sqrtpd`, `minpd`, `maxpd`, `andpd`,
    `andnpd`, `orpd` (alongside existing `xorpd`).
  - Packed `i64` arithmetic, 128-bit bitwise, & shift: `paddq`, `psubq`, `pand`, `pandn`, `por`, `psrlq` (alongside
    existing `pxor`, `psllq`).
  - 64-bit lane unpack, move, & shuffle: `unpcklpd`, `unpckhpd`, `punpcklqdq`, `punpckhqdq`, `movhlps`, `movlhps`,
    `pshufd`, `shufpd`.

### 1.2 `arm64` NEON (`paal/asm/arch/arm64/` & `paal/asm/text/arm64ops.py`)
- **`registers.py`:** Added `Arm64RegisterKind.V16B` (`v0.16b..v31.16b`) and `Arm64RegisterKind.V2D`
  (`v0.2d..v31.2d`) as first-class `Arm64Register` constants on `Arm64Registers` (reusing `RegField` fast-path
  encoding, table decoding, printing, and `_REGISTERS` O(1) text lookup).
- **`operands.py` & `printing.py`:** Added `Arm64VecElemKind.D` and frozen `Arm64VecElem(index, elem, lane)`
  (`no_gc=True, unboxed='auto'`), validating `0 <= index < 32` and `0 <= lane < 2`, formatted canonically as
  `v<n>.d[<lane>]`.
- **`fields/regs.py`, `encoding.py`, & `decoding.py`:**
  - Added `V16B`/`V2D` to `_FP_KINDS`, extended `DupRegField` to accept `_FP_KINDS` (for `mov vd.16b, vn.16b` as
    preferred alias of `orr vd.16b, vn.16b, vn.16b`), and added `VecElemField(reg_shift, lane_shift, lane_bits, elem)`.
  - Wired both `DupRegField` and `VecElemField` into `Arm64EncodingTable._field_kinds` (keeping `mov`, `dup`, `umov`,
    `ins`, and `ror` on the fast compiled dispatch index) and added a preallocated zero-alloc `VecElemField` lookup
    table in `decoding.py`.
- **`specs.py`:**
  - Completed 128-bit `q` memory coverage in `_add_load_store`: register-offset `ldr`/`str q` (`MemRegField(16)`,
    `[xn, xm{, lsl #4}]`) and `stp`/`ldp q` (`MemPairField(16)` in offset, pre-index, and post-index modes).
  - Added `_add_neon`:
    - 128-bit bitwise & copy (`v.16b`): `and`, `bic`, `orr`, `mov` (preferred alias of `orr` with `rn == rm`), `eor`,
      `not`, `mvn` (preferred alias of `not`).
    - 2x64-bit integer & pairwise: `add`, `sub`, `neg`, `addp d, v.2d`.
    - 2x64-bit floating-point & pairwise: `fadd`, `fsub`, `fmul`, `fdiv`, `fneg`, `fsqrt`, `fmin`, `fmax`, `fmla`,
      `fmls`, `faddp d, v.2d`.
    - 64-bit broadcast & lane extract/insert: `dup v.2d, x`, `dup v.2d, v.d[lane]`, `umov`/`mov x, v.d[lane]`,
      `ins`/`mov v.d[lane], x` (`mov` as preferred disassembly alias).
- **`text/arm64ops.py`:** Added precomputed `_VEC_ELEMS` (`v0.d[0]..v31.d[1]`) with fail-closed `AsmParseError` on
  malformed `vN.<elem>[...]` tokens, and fixed `_split_operands` so the single-`[` memory fast path only fires when
  `[` starts an operand rather than inside a vector lane like `v1.d[0]`.
- Regenerated AOT `_dataclasses.py` in `paal/asm/arch/{amd64,arm64}/` via `make gen`.

### 1.3 Verification (Phase 1.1)
- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, 100% `[unchanged]` `gen`, `flake8`, `mypy` across 1,534 files, all 7
  `precheck`s).
- `./python -m pytest paal/asm -q -n 16`: **560 passed**, 6 skipped, 7 xfailed, 0 failed.
  - `paal/asm/arch/amd64/tests/test_llvmsweeps.py`: **7,386** unique instructions matched byte-for-byte against both
    `llvm-mc` and GNU `x86_64-linux-gnu-as`, plus decode round-trips.
  - `paal/asm/arch/arm64/tests/test_llvmsweeps.py`: **1,841** unique instructions matched byte-for-byte against both
    `llvm-mc` and GNU `aarch64-linux-gnu-as`, plus decode round-trips and decoded-text reassembly through `llvm-mc`.
  - `paal/asm/tests/test_simd.py`: ELF/Mach-O object parity vs `llvm-mc`, disassemble -> re-parse byte-identity,
    preferred alias disassembly, and fluent `Amd64Assembler`/`Arm64Assembler` coverage of the full `x/vect` instruction
    sequences.
  - `paal/asm/tests/test_jit_amd64.py`: live native `amd64` JIT execution of SSE2 `f64` FMA + horizontal sum and `i64`
    xor/add reduction.
  - `paal/asm/tests/test_jit_arm64.py`: live `qemu-aarch64` execution of NEON 64-bit integer (`dup`/`add`/`str q`/
    `ldr q`/`eor`/`mov v.16b`/`mov x, v.d[0/1]`) and `f64` FMA + `faddp` kernels.
  - `paal/asm/tests/test_failclosed.py`: verified fail-closed encoding/decoding/parsing for reg-only SSE2 opcodes,
    out-of-range vector indices/lanes, and mismatched NEON arrangements.
  - `paal/asm/disasm/tests/test_disasm.py`: full QBE corpus decode round-trips passed on both `amd64` and `arm64`.
- `./python -m pytest paal/qbe/tests/test_asmemit.py paal/qbe/tests/test_jitcases.py -q -n 16`: **505 passed**, 2
  skipped, 0 failed (100% golden SHA-256 parity across `amd64` and `arm64`).

