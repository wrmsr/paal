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
2. **Phase 1.2 (`paal/asm`, AVX2/FMA3 & 32/8-bit widths):** Extend `paal/asm` with VEX (`C4`/`C5`, `ymm0..ymm15` +
   128-bit VEX) AVX/AVX2/FMA3 and 32/8-bit SSE/SSE4.1 on `amd64`, plus 32-bit (`v.4s`/`v.2s`/`.s[0..3]`) and 8-bit
   (`v.16b`/`.b[0..15]`/`b`/`h`) NEON on `arm64`, keeping the entire `paal/asm` toolbox verified while the rest of the
   stack stays frozen for release.
3. **Phase 2.1 (`paal/qbe` vector class & codegen):** Add internal `KV` vector class (`vbytes = 16`, `CPU_CAP_BASELINE
   = 0`), `O.v*` vector ops, `spiller` / `stack/reuse_slots` 16-byte slot support, `coldsink` / `remat` / `arm64/pair`
   handling, and dual-path `emit.py` + `asmemit.py` (`via_text=True` byte-identical).
4. **Phase 2.2 (`paal/qbe/opt/vect.py` + `paal/tools/c` wiring):** Port `x/vect/vect.c` into `paal/qbe/opt/vect.py`
   behind `CompileOptions.vectorize` (default `False` to preserve upstream QBE goldens), wire into `paal/tools/c`, and
   port `t2.ssa` / `bench.ssa` differential & execution tests.
5. **Later phases (TBD):** Narrower element widths (`w`/`s`/`b`/`h`) and AVX2 (`cpu_caps`) in QBE, plus `paal/hir` loop
   strip-mining and bounds-check hoisting.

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

---

## 2. Phase 1.2 - `paal/asm` AVX2/FMA3 & 32/8-Bit Widths

Scoped strictly to `paal/asm/` (leaving `paal/qbe`, `paal/hir`, `paal/mir`, and `paal/tools/c` untouched during release
feature freeze).

### 2.1 `amd64` 32/8-Bit SSE/SSE4.1 & 128/256-Bit AVX/AVX2/FMA3 (`paal/asm/arch/amd64/`)
- **`registers.py`:** Added `Amd64RegisterClass.YMM`, `YMM0..YMM15` (256-bit) on `Amd64Registers` (automatically wired
  into `Amd64Assembler` and `paal/asm/text/amd64ops.py`'s `%ymm0..%ymm15` lookup).
- **`forms.py`, `formcomp.py`, & `encoding.py`:**
  - Added `VexRole(cls, width)`, `vex_num` on `EncodeFields`/`DecodeFields`, and VEX metadata fields on
    `Amd64Encoding` (`require_mod_mem`, `vex_map`, `vex_pp`, `vex_l`, `vex_w`, `vex_wig`, `vex_alt_op`, `vex_alt_pp`,
    `vex_commute`).
  - Added `YMM_KIND = 257` dispatch kind in `formcomp.py`/`encoding.py` and full 2-byte `C5` + 3-byte `C4` VEX prefix
    assembly in `assemble_general`.
  - Implemented `llvm-mc` 2-byte `C5` VEX canonicalizations:
    1. VEX reg-reg moves (`vmovups`, `vmovupd`, `vmovaps`, `vmovapd`, `vmovdqa`, `vmovdqu`, `vmovq`, 3-op `vmovss`/
       `vmovsd`) switch to the store opcode (`0x11`/`0x29`/`0x7f`/`0xd6`) when `src >= 8` and `dst < 8` (matching both
       `llvm-mc` and GNU `as`), saving 1 byte and decoding losslessly back to the original instruction.
    2. Commutative `map=1` 3-op VEX reg-reg ops (`vadd*`, `vmul*`, `vand*`, `vor*`, `vxor*`, `vpadd*`, `vpmuludq`,
       `vpcmpeq*`, `vpminub`, `vpmaxub`, `vpavgb`, `vpand`, `vpor`, `vpxor`) swap `rm >= 8` and `vvvv < 8` to emit
       4-byte `C5` matching `llvm-mc`.
  - Unified `%fs:`/`%gs:` segment prefix emission across arities 1/2/3 in `encoding.py` (`emit_seg=False` in
    `_compile_entry3`) and enforced fail-closed `lock=True` rejection on all VEX forms (0..4 operands, with or without
    segment overrides).
- **`decoding.py`:**
  - Added 3-byte legacy escape tables `_DECODE_0F38` and `_DECODE_0F3A` (for SSE4.1 `pmulld`, `pmin*`/`pmax*`, `pabs*`,
    `pshufb`, `pmovzx*`/`pmovsx*`, `pextr*`/`pinsr*`).
  - Added VEX decode tables `_DECODE_VEX[1..3]` and `_decode_vex`, strictly rejecting legacy `66`/`F2`/`F3`/`LOCK` or
    `REX` prefixes before `C4`/`C5`, non-zero unused `vvvv`, unsupported VEX maps, and `mod==3`/`mod!=3` mismatches
    while preserving `%fs:`/`%gs:` segment re-attachment.
- **`specs.py`:**
  - **32/8-bit SSE/SSE4.1 (`_add_sse`):** `addps`/`subps`/`mulps`/`divps`/`sqrtps`/`minps`/`maxps`, `andps`/`andnps`/
    `orps`, `unpcklps`/`unpckhps`, `shufps`, `cvtps2pd`/`cvtpd2ps`/`cvtdq2ps`/`cvttps2dq`, `paddd`/`psubd`/`pmulld`/
    `pmuludq`/`pminsd`/`pmaxsd`/`pminud`/`pmaxud`/`pabsd`/`pcmpeqd`/`pcmpgtd`/`pcmpeqq`/`pcmpgtq`/`pslld`/`psrld`/
    `psrad`, `paddb`/`psubb`/`paddsb`/`psubsb`/`paddusb`/`psubusb`/`pminsb`/`pmaxsb`/`pminub`/`pmaxub`/`pavgb`/`pabsb`/
    `pcmpeqb`/`pcmpgtb`/`pshufb`/`punpcklbw`/`punpckhbw`/`punpckldq`/`punpckhdq`, `pmovzx*`/`pmovsx*`, `pmovmskb`, and
    `pextrb`/`pextrd`/`pextrq`/`pinsrb`/`pinsrd`/`pinsrq`.
  - **128/256-bit AVX/AVX2/FMA3 (`_add_avx2`):** `vzeroupper`/`vzeroall`, `vmov*` (`ups`/`upd`/`aps`/`apd`/`dqa`/
    `dqu`/`ss`/`sd`/`d`/`q`), `vadd*`/`vsub*`/`vmul*`/`vdiv*`/`vsqrt*`/`vmin*`/`vmax*`/`vand*`/`vor*`/`vxor*`/
    `vunpck*`/`vshuf*`/`vmovhlps`/`vmovlhps`, `vpadd*`/`vpsub*`/`vpmulld`/`vpmuludq`/`vpmin*`/`vpmax*`/`vpabs*`/
    `vpavgb`/`vpcmpeq*`/`vpcmpgt*`/`vpshufb`/`vpshufd`/`vpand*`/`vpor`/`vpxor`/`vpunpck*`, immediate & variable
    per-lane shifts (`vpsll*`/`vpsrl*`/`vpsra*`, `vpsllv*`/`vpsrlv*`/`vpsravd`), `vpmovmskb`, broadcasts
    (`vbroadcastss`/`sd`, `vpbroadcastb`/`d`/`q`), widening `vpmovzx*`/`vpmovsx*`, cross-lane `vextract*128`/
    `vinsert*128`/`vperm2*128`/`vpermq`/`vpermpd`/`vpermd`/`vpermps`, lane `vpextr*`/`vpinsr*`, FMA3
    (`vfmadd213*`/`vfmadd231*`/`vfmsub213*`/`vfmsub231*`), and packed `vcvt*` (`vcvtdq2ps`/`vcvttps2dq`/`vcvtps2pd`/
    `vcvtpd2ps`/`vcvtpd2psx`/`vcvtpd2psy`).

### 2.2 `arm64` 32/8-Bit NEON (`paal/asm/arch/arm64/` & `paal/asm/text/arm64ops.py`)
- **`registers.py` & `operands.py`:** Added `Arm64RegisterKind.B` (`b0..b31`), `H` (`h0..h31`), `V2S`
  (`v0.2s..v31.2s`), and `V4S` (`v0.4s..v31.4s`) on `Arm64Registers`, plus `Arm64VecElemKind.B` (16 lanes, `.b[0..15]`)
  and `Arm64VecElemKind.S` (4 lanes, `.s[0..3]`).
- **`fields/imms.py`, `fields/regs.py`, `encoding.py`, & `decoding.py`:**
  - Added `B`/`H`/`V2S`/`V4S` to `_FP_KINDS` and added `VecRShiftField(width)` for NEON right-shift immediates
    `1..width` (encoded as `(width - shift) & (width - 1)` at bit 16), wired into both `Arm64EncodingTable._field_kinds`
    and `_compile_field_decoder`.
- **`specs.py` (`_add_neon`):**
  - **4x32-bit (`v.4s`, `v.2s`, `.s[0..3]`):** integer `add`/`sub`/`mul`/`mla`/`mls`/`neg`/`abs`/`smin`/`smax`/`umin`/
    `umax`/`cmeq`/`cmgt`/`cmge`/`cmhi`/`cmhs`/`addp`/`addv s`/`sminv`/`smaxv`/`uminv`/`umaxv s`/`saddlv`/`uaddlv d`;
    FP `fadd`/`fsub`/`fmul`/`fdiv`/`fneg`/`fabs`/`fsqrt`/`fmin`/`fmax`/`fmla`/`fmls`/`faddp v.4s`/`faddp s, v.2s`/
    `scvtf`/`ucvtf`/`fcvtzs`/`fcvtzu`; `dup`/`umov`/`mov`/`ins` (with `mov` preferred for `.s[lane]`).
  - **16x8-bit (`v.16b`, `.b[0..15]`, `b`/`h`):** `add`/`sub`/`sqadd`/`uqadd`/`sqsub`/`uqsub`/`urhadd`/`neg`/`abs`/
    `smin`/`smax`/`umin`/`umax`/`cmeq`/`cmgt`/`cmge`/`cmhi`/`cmhs`/`cnt`/`addp`/`addv b`/`sminv`/`smaxv`/`uminv`/
    `umaxv b`/`saddlv`/`uaddlv h`; `dup`/`umov`/`smov` (`w` and `x`)/`ins`/`mov` (with `mov` preferred for `ins`, and
    `umov` canonical for byte extract).
  - **Cross-width symmetry (`8`/`32`/`64`-bit):** `v.2d` `abs`/`fabs`/`cmeq`/`cmgt`/`cmge`/`cmhi`/`cmhs`/`scvtf`/
    `ucvtf`/`fcvtzs`/`fcvtzu`; immediate & per-lane shifts (`shl`, `sshr`, `ushr`, `sshl`, `ushl`); shuffles & selects
    (`bsl`, `ext`, `zip1`, `zip2`, `uzp1`, `uzp2`, `trn1`, `trn2`).
- **`text/arm64ops.py`:** Extended `_VEC_ELEMS` to include all `v{0..31}.s[0..3]` and `v{0..31}.b[0..15]` entries while
  failing closed on out-of-range lanes like `v0.s[4]` or `v0.b[16]`.
- Regenerated AOT `_dataclasses.py` in `paal/asm/arch/{amd64,arm64}/`.

### 2.3 Verification (Phase 1.2)
- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, 100% `[unchanged]` `gen`, `flake8`, `mypy` across 1,541 files, all 7
  `precheck`s).
- `./python -m pytest paal/asm -q -n 16`: **568 passed**, 6 skipped, 7 xfailed, 0 failed.
  - `paal/asm/arch/amd64/tests/test_llvmsweeps.py`: **11,823** unique instructions matched byte-for-byte against
    `llvm-mc` (zero exclusions) and cross-checked against GNU `x86_64-linux-gnu-as` (filtering only the two documented
    `llvm`-vs-`gas` canonicalizations: `xchg` operand order and `map=1` commutative VEX `src2>=8, src1<8` 2-byte `C5`
    swaps), plus 100% decode round-trips.
  - `paal/asm/arch/arm64/tests/test_llvmsweeps.py`: **2,541** unique instructions matched byte-for-byte against both
    `llvm-mc` and GNU `aarch64-linux-gnu-as`, plus 100% decode round-trips and decoded-text reassembly through
    `llvm-mc`.
  - `paal/asm/tests/test_simd.py`: ELF/Mach-O object parity vs `llvm-mc`, disassemble -> re-parse byte-identity, and
    canonical alias checks for SSE2/SSE4.1/AVX/AVX2/FMA3 and 64/32/8-bit NEON.
  - `paal/asm/tests/test_jit_amd64.py`: live native `amd64` AVX2/FMA3 JIT execution (4x`f64` `vfmadd213pd` +
    `vextractf128` reduction, 8x`i32` `vpmulld`+`vpaddd` reduction, and 32x`u8` `vpcmpeqb`+`vpmovmskb` search with
    `vzeroupper`).
  - `paal/asm/tests/test_jit_arm64.py`: live `qemu-aarch64` execution of 32-bit NEON (`v.4s` `mul`+`shl`+`addv` +
    `scvtf`+`faddp v.4s`+`faddp s, v.2s`) and 8-bit NEON (`v.16b` `dup`+`cnt`+`cmeq`+`ushr`+`addv b`+`umov`+`uaddlv h`).
  - `paal/asm/tests/test_failclosed.py`: fail-closed checks for `lock` on VEX (all arities including `%fs:`), legacy/REX
    before VEX, non-zero unused `vvvv`, width/memory restrictions, NEON `.s[4]`/`.b[16]`/`mov w, v.b[0]`, and shift
    bounds (`shl #width`, `sshr/ushr #0` and `#width+1`).
- `./python -m pytest paal/qbe/tests/test_asmemit.py paal/qbe/tests/test_jitcases.py -q -n 16`: **505 passed**, 2
  skipped, 0 failed (100% golden SHA-256 parity across `amd64` and `arm64`, zero QBE changes).

