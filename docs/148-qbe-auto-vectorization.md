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

---

## 3. Phase 1.3 - `paal/asm` 16-Bit Widths, Widening/Narrowing, Byte Shifts, Rounding, & NEON `movi`/`tbl`

Still strictly scoped to `paal/asm/` (leaving `paal/qbe`, `paal/hir`, `paal/mir`, and `paal/tools/c` untouched).

### 3.1 `amd64` 16-Bit SSE/SSE4.1/AVX2 + Byte Shifts, Align, Dup-Moves, SAD, & Rounding
- **`specs.py` (`_add_sse` & `_add_avx2`):**
  - **16-bit integer (SSE/SSE4.1 + 128/256-bit VEX):** `paddw`/`psubw`, saturating `paddsw`/`psubsw`/`paddusw`/
    `psubusw`, `pmullw`/`pmulhw`/`pmulhuw`/`pmaddwd`/`pmaddubsw`, `pminsw`/`pmaxsw`/`pminuw`/`pmaxuw`, `pabsw`,
    `pavgw`, `pcmpeqw`/`pcmpgtw`, immediate shifts `psllw`/`psrlw`/`psraw`, `punpcklwd`/`punpckhwd`,
    `pshuflw`/`pshufhw`, narrowing packs `packsswb`/`packuswb`/`packssdw`/`packusdw`, widening extensions
    `pmovzxbw`/`pmovsxbw`/`pmovzxwd`/`pmovsxwd`/`pmovzxwq`/`pmovsxwq`, `vpbroadcastw`, and 16-bit lane ops
    `pextrw`/`vpextrw` (both reg-only `0F C5` with `require_mod_reg=True` and memory `0F 3A 15`) + `pinsrw`/`vpinsrw`
    (with `vex_commute=True` on commutative `map=1` VEX ops to match `llvm-mc` 2-byte `C5`).
  - **Byte shifts, sliding-window align, dup-moves, SAD, & rounding (SSE4.1 + 128/256-bit VEX):**
    `pslldq`/`psrldq`/`vpslldq`/`vpsrldq` (reg-only `0x73 /7,/3`), `palignr`/`vpalignr`, `movddup`/`movsldup`/
    `movshdup` + `vmovddup`/`vmovsldup`/`vmovshdup`, `psadbw`/`vpsadbw`, and `roundps`/`roundpd`/`roundss`/`roundsd`
    + `vroundps`/`vroundpd`/`vroundss`/`vroundsd`.

### 3.2 `arm64` 16-Bit NEON, Widening/Narrowing, `movi`/`mvni`, `fcvtl`/`fcvtn`, `frint*`, `rev*`, & `tbl`/`tbx`
- **`registers.py`, `operands.py`, & `printing.py`:**
  - Added `Arm64RegisterKind.V8B` (`v0.8b..v31.8b`), `V4H` (`v0.4h..v31.4h`), and `V8H` (`v0.8h..v31.8h`) on
    `Arm64Registers`, plus `Arm64VecElemKind.H` (`.h[0..7]`).
  - Added frozen `Arm64VecRegList(start, count, kind)` (`no_gc=True, unboxed='auto'`), representing 1..4 consecutive
    vector registers wrapping mod 32 and formatted canonically as `{v0.16b, v1.16b}` (reusable for future `ld1`/`st1`..
    `ld4`/`st4` structure loads/stores as well).
- **`fields/regs.py`, `fields/imms.py`, `encoding.py`, & `decoding.py`:**
  - Added `VecRegListField(shift, count, kind)` and `VecModImmField(shifts)` (packing `movi`/`mvni` `imm8` across
    `a:b:c` bits 18:16 and `d:e:f:g:h` bits 9:5, with optional `lsl #8/#16/#24` in bits 14:13), both wired into
    `Arm64EncodingTable._field_kinds` and precompiled decoders in `decoding.py`.
- **`specs.py` (`_add_fp_and_sys` & `_add_neon`):**
  - **8x16-bit NEON (`v.8h`, `.h[0..7]`):** `add`/`sub`/`sqadd`/`uqadd`/`sqsub`/`uqsub`/`urhadd`/`mul`/`mla`/`mls`/
    `neg`/`abs`/`smin`/`smax`/`umin`/`umax`/`cmeq`/`cmgt`/`cmge`/`cmhi`/`cmhs`/`addp`/`addv h`/`sminv`/`smaxv`/`uminv`/
    `umaxv h`/`saddlv`/`uaddlv s`, shifts (`shl`/`sshr`/`ushr`/`sshl`/`ushl`), shuffles (`zip*`/`uzp*`/`trn*`), and
    `dup`/`umov`/`smov`/`ins`/`mov` (`mov` aliases `ins` while `umov`/`smov` stay canonical for `.h`).
  - **Widening & narrowing (8 <-> 16 <-> 32 <-> 64):** `sxtl`/`sxtl2`, `uxtl`/`uxtl2`, `xtn`/`xtn2`, `sqxtn`/`sqxtn2`,
    `uqxtn`/`uqxtn2`, `sqxtun`/`sqxtun2`, `saddl`/`saddl2`, `uaddl`/`uaddl2`, `ssubl`/`ssubl2`, `usubl`/`usubl2`,
    `smull`/`smull2`, `umull`/`umull2`, `smlal`/`smlal2`, `umlal`/`umlal2`.
  - **Constants, FP conversions/rounding, reversals, ABD, & table lookup:** `movi` (`v.16b`/`v.8h`/`v.4s`), `mvni`
    (`v.8h`/`v.4s`), `fcvtl`/`fcvtl2`/`fcvtn`/`fcvtn2`, scalar (`s`/`d`) & vector (`v.4s`/`v.2d`) `frintn`/`frintm`/
    `frintp`/`frintz`/`frinta`, `rev16`/`rev32`/`rev64`, `sabd`/`uabd`/`saba`/`uaba`, and 1..4-register `tbl`/`tbx`.
- **`text/arm64ops.py`:** Extended `_VEC_ELEMS` with `.h[0..7]`, updated `_split_operands` to track `{...}` brace depth
  alongside `[...]`, and added `_parse_vec_reg_list` accepting both comma lists (`{v31.16b, v0.16b}`) and hyphen ranges
  (`{v4.16b - v7.16b}`) while failing closed on empty, non-consecutive, mixed-kind, non-vector, or >4-register lists.
- Regenerated `paal/asm/arch/arm64/_dataclasses.py`.

### 3.3 Verification (Phase 1.3)
- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, 100% `[unchanged]` `gen`, `flake8`, `mypy` across 1,542 files, all 7
  `precheck`s).
- `./python -m pytest paal/asm -q -n 16`: **572 passed**, 6 skipped, 7 xfailed, 0 failed.
  - `paal/asm/arch/amd64/tests/test_llvmsweeps.py`: **13,734** unique instructions matched byte-for-byte vs `llvm-mc`
    (zero exclusions), cross-checked vs GNU `x86_64-linux-gnu-as`, and 100% decode round-trip.
  - `paal/asm/arch/arm64/tests/test_llvmsweeps.py`: **3,224** unique instructions matched byte-for-byte vs both
    `llvm-mc` and GNU `aarch64-linux-gnu-as`, plus 100% decode round-trip and decoded-text reassembly through `llvm-mc`.
  - `paal/asm/tests/test_simd.py`: ELF/Mach-O parity vs `llvm-mc`, disassemble -> re-parse byte-identity (including
    `{v4.16b - v7.16b}` range lists and `movi`/`mvni` shifted immediates), and `.h[lane]` alias checks.
  - `paal/asm/tests/test_jit_amd64.py`: added live native AVX2 JIT execution tests for 8->16 widening `vpmovzxbw` +
    `vpmaddwd` + `vpsrldq` dot-product reduction and `vpsadbw` + `vroundpd` floor reduction.
  - `paal/asm/tests/test_jit_arm64.py`: added live `qemu-aarch64` execution tests for `movi` + `v.8h` + `uqxtn`/
    `sqxtn`/`uxtl` widening/narrowing and 2-register `tbl {v0.16b, v1.16b}` + `fcvtl` + `frintm` floor reduction.
  - `paal/asm/tests/test_failclosed.py`: added fail-closed checks for reg-only `pextrw`/`vpextrw`/`vpsllw`/`vpsrldq`,
    `Arm64VecRegList` bounds & malformed `{...}` lists, `v.8h` shifts, `movi` shift/range bounds, and `.h[8]`/`mov w,
    v.h[0]`.
- `./python -m pytest paal/qbe/tests/test_asmemit.py paal/qbe/tests/test_jitcases.py -q -n 16`: **505 passed**, 2
  skipped, 0 failed (100% golden SHA-256 parity across `amd64` and `arm64`, zero QBE changes).

---

## 4. Phase 2.1 - `paal/qbe` Vector Class (`KV`), Regalloc/Spill/Stack Support, & Dual-Path Codegen

Feature freeze lifted; added internal 128-bit vector IR, register allocation / spilling / stack-slot coloring, pass
safety, and dual-path (`emit.py` + `asmemit.py`) SSE2 (`amd64`) and NEON (`arm64`) codegen to `paal/qbe`, keeping
`CompileOptions.vectorize` off by default so all upstream QBE and JITcase goldens stay 100% byte-identical.

### 4.1 IR, Ops, Options, & Targets (`paal/qbe/ir/` & `paal/qbe/arch/*/targ.py`)
- **`ir/types.py`:** Added internal `KV = 7` class (`kbase(k) = (k >> 1) & 1` so `kbase(KV) == 1`, `kwide(KV) == 1`,
  and `KS | KV == KD | KV == KV` for parallel-move cycle width promotion). Widened `Op.argcls` to 8-entry tuples per
  operand, and added `Target.vbytes: int = 0` and `Target.vsave_full: bool = False`.
- **`ir/ops.py`:** Added 18 internal vector ops (`O.vload`, `O.vstore`, `O.vsplatl`, `O.vsplatd`, `O.vaddl`, `O.vsubl`,
  `O.vand`, `O.vor`, `O.vxor`, `O.vaddd`, `O.vsubd`, `O.vmuld`, `O.vdivd`, `O.vredaddl`, `O.vredandl`, `O.vredorl`,
  `O.vredxorl`, `O.vredaddd`) and `is_vec(o)` in `PAAL_OPS`, keeping `OPS` verbatim against upstream `golden/ops.txt`
  while populating slot `KV` in `optab` for `O.load`, `O.copy`, and `O.swap`.
- **`ir/options.py` & `ir/dump.py`:** Added `CompileOptions.vectorize` / `vectorize_fast_math` (default `False`, also
  forwarded by `CompileOptions.for_jit`), `DebugFlags.vect` (`-d V`), and `_KTOC = 'wlsd???v'`.
- **`arch/{amd64,arm64}/targ.py`:** Set `vbytes = 16` on `amd64_*` and `arm64_*` (`rv64` stays `0`) and
  `vsave_full = True` on `amd64_win` (whose prologue/epilogue saves full 128-bit `xmm6..15` via `movups`).

### 4.2 Analysis, Optimization, Regalloc, Spilling, & Stack Coloring
- **Alias / Load / Mem / GCM / Remat (`analysis/alias.py`, `opt/{load,mem,gcm,remat}.py`):**
  - Marked `O.vload` non-escaping on `arg0`, `O.vstore` non-escaping on `arg1` with `STORESZ[O.vstore] = 16`, and
    extended `loadsz` (`O.vload` / `O.load(KV)` -> 16).
  - Treated `O.vstore` as a `_MBARRIER` in `opt/load.py` (skipping `KV` in scalar load forwarding), added
    `O.vload`/`O.vstore` to `opt/mem.py`'s `_MEMKIND`, `opt/gcm.py`'s `_ELIM`/`_ADDRARG`, and `opt/remat.py`'s
    address-folding/cold-sinking checks.
- **Spiller & Cold-Sink (`regalloc/spill/{spiller,coldsink}.py`, `regalloc/rega/{state,pmoves,edges}.py`):**
  - `spiller._slot` allocates `vbytes // 4` (= 4) 4-byte units from `_slot8` (8-byte aligned) for `KV`; `_store` emits
    `O.vstore` for `KV` temps.
  - At call and `O.coldmap` boundaries, when `not target.vsave_full` (notably `arm64`, where AAPCS64 `d8..d15` only
    preserves the low 64 bits), `spiller` forces live `KV` temporaries to spill rather than assuming callee-saved FP
    preservation.
  - Updated `coldsink.py` and `rega/edges.py` to recognize and emit `O.vstore` for cold-sunk `KV` spills; added 2-addr
    vector binary ops to `TWO_ADDR` in `rega/state.py`; upgraded `pmoves.py`'s shared `pm_slot` temp class to `KV` when
    a `KV` cycle uses it so stack coloring sees all 16 bytes.
- **Stack-Slot Coloring (`regalloc/stack/{narrow,wide}.py`):** Extended both the single-word (`narrow`) and multi-word
  58-bit (`wide`) interference colorers to compute 4-unit (`KV` / `O.vload` / `O.vstore`) widths and place 4-unit
  8-byte-aligned slots safely without overflowing `extent` or straddling 58-bit word boundaries (`_EVEN58_W4`,
  `tail_mask4`, `pos_bit4`), preserving `prefer_high` mirroring.
- **ARM64 Post-RA Pairing (`arch/arm64/pair.py`):** Added `O.vload`, `O.vstore`, and `IP1`-clobbering integer
  reductions (`O.vredaddl..O.vredxorl`) to `_PURE_STOP_OPS`, and updated `_mem_span` to report 16-byte spans for
  `O.vload`, `O.vstore`, and `KV` `O.copy`.

### 4.3 `amd64` SSE2 & `arm64` NEON Selection and Dual-Path Emitters
- **`amd64` (`isel/{matchers,selector}.py`, `emitbase.py`, `emit.py`):**
  - Added `SVSPLAT` selection (materializing `RCON` scalar splat args via `O.copy`), `SLOAD`/`SSTORE` selection for
    `O.vload`/`O.vstore` (including `%rip`-relative globals and `MEM_CLOBBER` barrier on `O.vstore`), and `SEMIT` for
    vector arithmetic and reductions.
  - Added `KV` / `O.v*` `OMAP` templates (`movups`, `movq`+`punpcklqdq`, `unpcklpd`, `paddq`, `psubq`, `pand`, `por`,
    `pxor`, `addpd`, `subpd`, `mulpd`, `divpd`), 2-address `to == arg1` preservation via `xmm15` for `vsubl`/`vsubd`/
    `vdivd`, horizontal reductions (`pshufd $238` + op + `movq` for `i64`; `movhlps` + `addsd` for `f64`), and `KV`
    copies (`movaps` reg-reg, `movups` reg/slot, `xmm15` bounce for slot-slot) in `Amd64EmitBase`, automatically
    shared by both `emit.py` and `asmemit.py`.
  - Updated `_Amd64WinabiEmitfn._winabi_uses_xmm15` so Win64 saves/restores `xmm15` whenever vector reductions or
    2-address `vsubl`/`vsubd`/`vdivd` use it.
- **`arm64` (`isel/{addressing,selector}.py`, `emitbase.py`, `emit.py`, `asmemit.py`):**
  - Extended `seladdr` and `selector.py` to fold fast-local `SLOT`, scaled/unscaled offsets (`[base, #off]` up to
    `4095 * 16` / `ldur`/`stur`), and scaled register offsets (`[base, idx, lsl #4]`) for `O.vload`/`O.vstore`.
  - Extended `rname`, `_KOVERRIDES` (`%Q`), `OMAP`/`UNSCALED_FORMATS`, `_fixmem` (automatically using direct
    `ldr`/`str qN, [x29, #off]` when 16-byte aligned and falling back to `O.addr` when 8-byte-only aligned or out of
    range), and `_emitcopy` (`KV` reg-reg, reg-slot, slot-reg, slot-slot via `q31`) in `Arm64EmitBase`, with matching
    `_emit_vec` implementations in `emit.py` and `asmemit.py` (`dup`, `add`/`sub`/`and`/`orr`/`eor`/`fadd`/`fsub`/
    `fmul`/`fdiv`, `faddp`, `mov x, v.d[0/1]` + `x17` reductions, `mov v.16b`, and `v31.16b` swaps).
- Regenerated `paal/qbe/_dataclasses.py`.

### 4.4 Verification (Phase 2.1)
- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, 100% `[unchanged]` `gen`, `flake8`, `mypy` across 1,555 files, all 7
  `precheck`s).
- `./python -m pytest paal/qbe/tests/test_vec_codegen.py -v`: **79 passed**, 0 failed, 0 skipped:
  - Foundation/IR/options/target checks, IR `=v` dump check, direct `amd64` 2-address & `KV` copy parity, direct
    `arm64`/`arm64_apple` `KV` copy (16B-aligned, 8B-only-aligned, slot-slot) & swap parity, and `reuse_slots` unit
    tests for `KV` on both `narrow` and `wide` (`> 58` slots) paths with `prefer_high=False/True`.
  - **64 dual-path parity cases** (8 synthetic `KV` functions covering all 18 `O.v*` ops, `dot_f64_loop` with `KV`
    phis, `kv_swap_loop` cycle swaps, `kv_spill34` with 34 simultaneously live `KV` vectors, `kv_across_call` with live
    `KV` across a 20-vector clobbering callee, `vstore_barrier` memory-ordering test, and `kv_coldsink` hot/cold
    sinking) linking **byte-for-byte identically** between `emitfn` -> `assemble_text` and direct `asmemitfn` across
    `amd64_sysv`, `amd64_apple`, `arm64`, and `arm64_apple` in both `textonly=False` and `textonly=True` modes, plus
    `amd64_win` `xmm15` callee-save check.
  - **Live native `amd64_sysv` JIT execution** (`map_executable` + `ctypes`) verifying exact numerical results for all
    8 test functions.
  - **Live `qemu-aarch64` execution** (`paal/asm` `ElfWriter` + `aarch64-linux-gnu-ld` + `qemu-aarch64`) verifying
    exact numerical results for all 8 test functions, including 34-live `KV` spills and full 128-bit `KV` preservation
    across clobbering calls.
- `./python -m pytest paal/qbe paal/asm -q -n 16`: **2,508 passed**, 210 skipped, 7 xfailed, 0 failed (100% upstream
  QBE and JITcase golden SHA-256 parity preserved).

---

## 5. Phase 2.2 - `paal/qbe/opt/vect.py` Loop Auto-Vectorizer & `paal/tools/c` Integration

Ported the `x/vect/vect.c` loop auto-vectorizer into `paal/qbe/opt/vect.py`, wired it cleanly into the `paal/qbe`
pipeline and CLI as well as `paal/tools/c`, and ported the `x/vect` differential test suite (`t2.ssa`, `harness.c`,
`bench.ssa`) plus end-to-end C-to-SIMD tests.

### 5.1 Loop Auto-Vectorizer (`paal/qbe/opt/vect.py`)
- Implemented `vectorize(fn, target, *, fast_math=False, dumper=None, check_abort=None) -> bool` as a reentrant,
  zero-global-state `_Vectorizer` pass using slotted `@dc.dataclass` records (`_Pi`, `_Ii`; regenerated in
  `paal/qbe/_dataclasses.py` - 88 classes, 79 installers).
- **Eligibility & legality:**
  - Targets single-block, bottom-tested counted loops (`@L`) with a single preheader `@P`, up to 16 phis (`_MAX_PHIS`),
    a unit-stride `i64` control induction (`+1`) tested by `csltl`, `cultl`, or `cnel` against a loop-invariant bound,
    and integer (`add`, `and`, `or`, `xor`) or fast-math floating-point (`add` with `fast_math=True`) reductions.
  - Classifies every instruction into skip / scalar-affine (`_KSCAL`) / induction step (`_KIVN`) / consecutive 64-bit
    load (`_KLOAD`, stride `8`) / consecutive 64-bit store (`_KSTORE`, stride `8`) / widened 64-bit-lane vector op
    (`_KVEC`: `add`/`sub`/`and`/`or`/`xor` on `l`; `add`/`sub`/`mul`/`div` on `d`). Rejects `imul`, narrow widths,
    non-unit strides, multi-block loop bodies, internal side effects, and excessive unique splats (`_MAX_SPLATS = 16`).
  - Uses `wrap64` on affine step arithmetic and adds a signed-wrap guard (`ctrl.init <s bound`) on `csltl` alongside the
    `cultl` guard.
- **Transformation & CFG stitching:**
  - Emits runtime non-overlap alias checks (`|base_w - base_r| >= n * 8`, up to `_MAX_CHECKS = 12`) plus trip-count
    (`n >= VF`) checks in `@G`, scalar invariant splats (`vsplatl`/`vsplatd`, deduplicated by `(ref, cls)`) and
    reduction identity setup in `@VP`, the widened `VF = vbytes // 8` vector loop `@V` (with `blk_v.loop` clamped to
    `10_000_000`), horizontal reduction merge (`vred*`) and scalar epilogue handoff in `@M`, and routes fallback / tail
    iterations into the original scalar loop `@L`.
  - Updates `pred.targets` alongside `s1`/`s2` when redirecting `@P -> @G` and supports `-d V` (`DebugFlags.vect`)
    diagnostics via `IrDumper.write` / `print_fn`.

### 5.2 Pipeline & Compiler Integration (`paal/qbe` & `paal/tools/c`)
- **`paal/qbe/driver.py`:** Runs `vect.vectorize(...)` at the end of `_run_opt_phase` when `not fast and
  self.options.vectorize and t_.vbytes`, invalidating and refreshing `cfg`/`use`/`dom` and running `ssa.ssacheck(fn)`
  when vectorized (without re-running `gcm`, matching `x/vect` so `@VP` splats stay anchored in the vector preheader).
- **`paal/qbe/main.py`:** Added `--vectorize` and `--vectorize-fast-math` CLI flags forwarded to `CompileOptions`.
- **`paal/tools/c/`:**
  - Added `vectorize: bool = False` and `vectorize_fast_math: bool = False` to `OptimizeConfig` (`configs.py`).
  - Forwarded both flags into binary (`AsmOut`) and assembly-text `CompileOptions` in `backend/qbeimpl.py`.
  - Promoted `-ftree-vectorize`, `-fno-tree-vectorize`, `-fvectorize`, `-fno-vectorize`, `-ffast-math`, and
    `-fno-fast-math` from `_IGNORED_EXACT_FLAGS` to active options in `args.py` (preserving strict core isolation from
    `args.py`), and added `--vectorize` / `--vectorize-fast-math` to `cli.py`.
  - Verified that `paal/tools/c`'s existing `LoopRotatePass` at `-O1`/`-O2` naturally produces the exact bottom-tested
    single-block loop shape `vect.py` expects, so standard C `for (long i = 0; i < n; i++)` loops auto-vectorize cleanly
    on both `amd64` (SSE2) and `arm64` (NEON).

### 5.3 Verification (Phase 2.2)
- `paal/qbe/tests/test_vect.py` (**24 passed**, 0 failed, 0 skipped):
  - `-d V` diagnostic parity against `x/vect` across all 9 `t2.ssa` kernels (`fma`, `xorsum`, `axpy`, `imix`, `dot`,
    `bump`, `press` [16 splats], `imul`, `press2` [34 live vectors]), strip-mined vs polled loops (`fma_strip64`,
    `sum_strip64`, `sum_poll64`), legality/rejection cases (`bad_stride`, `narrow_w`, `non_unit_iv`, `rv64`, `fast=True`,
    `vectorize=False`), and `paal.qbe` CLI `--vectorize`/`--vectorize-fast-math` flags.
  - **16 dual-path parity cases** (`T2_IL + BENCH_IL` across `amd64_sysv`, `amd64_apple`, `arm64`, `arm64_apple` x
    `fast_math=False/True` x `textonly=False/True`) verifying byte-for-byte identical linked output between `emitfn` ->
    `assemble_text` and direct `asmemitfn`, plus `amd64_win` vectorized codegen.
  - **Live native `amd64_sysv` JIT differential matrix** (`fast_math=False/True`): all 9 `t2.ssa` kernels plus
    strip-mined loops verified against scalar reference compilations across all 12 overlap patterns from `harness.c`
    (disjoint, identical, +/-1/+/-2 loop-carried overlaps) and 14 trip counts (`0..9, 15, 16, 17, 63, 64`).
  - **Live `qemu-aarch64` differential execution**: all 9 `t2.ssa` kernels (including overlapping `c == a + 1`,
    16-splat `press`, 34-vector spilling `press2`, and fast-math `dot`) verified against scalar `*_ref` builds under
    `qemu-aarch64`.
- `paal/tools/c/tests/test_vectorize.py` + `paal/tools/c/tests/test_args.py` (**5 new tests, all passed**):
  - `OptimizeConfig` marshal round-trip, GCC/Clang flag parsing (`-ftree-vectorize`, `-fvectorize`, `-ffast-math`, and
    `-fno-*` overrides in `test_args.py`), C-to-SIMD codegen checks on both `amd64` and `arm64` (scalar vs strict vs
    fast-math), and live native `amd64_sysv` execution of C-compiled `fma_c`, `xorsum_c`, and `dot_c` across edge trip
    counts and overlapping (`c == a + 1`) pointers.
- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, 100% `[unchanged]` `gen`, `flake8`, `mypy` across 1,558 source files,
  all 7 `precheck`s).
- `./python -m pytest paal/qbe paal/asm paal/tools/c -q -n 16`: **2,659 passed**, 210 skipped, 7 xfailed, 0 failed
  (100% upstream QBE, JITcase, `paal/asm`, and `paal/tools/c` parity preserved).

---

## 6. Phase 3 - Narrower Element Widths (32-Bit & 8-Bit) & 256-Bit AVX2 Codegen

Extended `paal/qbe` and `paal/tools/c` to support **32-bit (`w`/`s`)** and **8-bit (`b`)** SIMD vectorization across
SSE2, AVX2, and NEON, plus full **256-bit AVX2 (`vbytes = 32`, `ymm0..ymm15`, `vzeroupper`)** codegen gated cleanly
behind `CPU_CAP_AMD64_AVX2` (keeping `CPU_CAP_BASELINE = 0` and all upstream QBE / JITcase goldens byte-identical).

### 6.1 CPU Capability, Vector Ops, & 32-Byte Spill/Stack Plumbing
- **`paal/targets.py`:** Added `CPU_CAP_AMD64_AVX2 = 1 << 1` (`'avx2'`), host probing (`_probe_amd64_avx2` via
  `/proc/cpuinfo` on Linux and `sysctl hw.optional.avx2_0` on Darwin), and wired it into `host_cpu_caps('amd64')` while
  keeping `baseline_cpu_caps('amd64', ...)` at `0`.
- **`paal/qbe/ir/{types,ops}.py`:**
  - Added `Target.avx2: bool = False` and `Target.has_vmulw: bool = False`.
  - Added 22 internal vector ops (`vsplatw`, `vsplats`, `vsplatb`, `vaddw`, `vsubw`, `vmulw`, `vadds`, `vsubs`,
    `vmuls`, `vdivs`, `vaddb`, `vsubb`, `vredaddw`, `vredandw`, `vredorw`, `vredxorw`, `vredadds`, `vredaddb`,
    `vredandb`, `vredorb`, `vredxorb`, `vget0`; `NOP = 249 < 256`), generalized `_tv` to support multiple result classes
    (allowing `vred*` to lower into `KV` + `vget0` during `amd64/isel`), updated `is_vec(o)`, and added `is_vred(o)`.
- **`paal/qbe/arch/{amd64,arm64}/targ.py` & `paal/qbe/main.py`:**
  - Added `avx2: bool = False` to `t_amd64_sysv`, `t_amd64_apple`, and `t_amd64_win` (setting `vbytes = 32`,
    `has_vmulw = True`, and `vsave_full = not avx2` on `amd64_win` since Win64 only preserves the low 128 bits of
    `xmm6..xmm15`). Set `has_vmulw = True` on `arm64`. Added `--avx2` to `paal/qbe/main.py`.
- **`paal/qbe/regalloc/{rega/{state,pmoves},stack/{narrow,wide}}.py` & `paal/qbe/driver.py`:**
  - Added the new vector binary ops to `TWO_ADDR` and added a dedicated `pm_vslot` (`vbytes // 4 = 8` units = 32 bytes)
    in `pmoves.py` for AVX2 `KV` parallel-move cycles without affecting scalar frame layouts.
  - Generalized `stack.reuse_slots` (`narrow.py` and `wide.py`) with `vbytes: int = 16` (passed from `driver.py`),
    supporting 8-unit (32-byte) 8-byte-aligned spill slots (`even_positions_w8`, `_EVEN58_W8`, `tail_mask8`,
    `pos_bit8`) without overflowing `extent` or straddling 58-bit word boundaries.

### 6.2 `amd64` 32/8-Bit SSE2 & 256-Bit AVX2 Dual-Path Codegen (`paal/qbe/arch/amd64/`)
- **`isel/{matchers,selector}.py`:** Extended `SVSPLAT` to all five `vsplat*` ops and added `SVRED`, lowering
  GPR-destination reductions that require two vector registers (`vred*w`, `vred*b`, and AVX2 `vred*l`) into
  `t =v vred* %v` followed by `to = vget0 t` (keeping baseline SSE2 `vred*l` on its Phase 2.1 3-instruction sequence).
- **`emitbase.py`, `emit.py`, & `asmemit.py`:**
  - Added `%Y` (`SYMM` -> `ymm0..ymm15`) and `%X` (`SXMM` -> `xmm0..xmm15`) register-size specifiers across both
    `emit.py` and `asmemit.py`.
  - Added baseline SSE2 32/8-bit templates (`movd`+`pshufd`, `shufps`, `movd`+`punpcklbw`+`punpcklwd`+`pshufd`,
    `paddd`/`psubd`/`addps`/`subps`/`mulps`/`divps`/`paddb`/`psubb`, and tree reductions using `movhlps`/`pshufd`/
    `pshuflw`/`psrldq` - zero SSE4.1 required on baseline).
  - Added full 256-bit 3-address VEX/AVX2 table (`_AVX2_OMAP_FORMATS`: `vmovups`/`vmovaps`, `vpbroadcast*`/
    `vbroadcast*`, `vpadd*`/`vpsub*`/`vpmulld`/`vadd*`/`vsub*`/`vmul*`/`vdiv*`, `vmovd`/`vmovq`) and 256-bit tree
    reductions (`vextractf128`/`vextracti128` + 128-bit VEX folding).
  - Emits `vzeroupper` before `call`, `ret` (epilogue), and `coldmap` trampolines whenever `target.avx2` and the
    function actually uses `KV` / `is_vec` (zero `vzeroupper` emitted in scalar functions), updates Win64 epilogue and
    `_winabi_uses_xmm15`, and includes `(target.avx2, e.uses_avx2)` in `asmemit.py`'s `ins_memo` flavor key.

### 6.3 `arm64` 32/8-Bit NEON Dual-Path Codegen (`paal/qbe/arch/arm64/`)
- Extended `emitbase.py`, `emit.py`, and `asmemit.py` identically for:
  - 32-bit `v.4s`: `dup v.4s, w` / `v.s[0]`, `add`/`sub`/`mul`/`fadd`/`fsub`/`fmul`/`fdiv`, `faddp v.4s`+`faddp s`,
    `addv s31`+`mov w, v31.s[0]`, and `ext #8`+bitwise+lane-extract for `vred{and,or,xor}w`.
  - 8-bit `v.16b`: `dup v.16b, w`, `add`/`sub`, `addv b31`+`umov w, v31.b[0]`, and `ext #8`+bitwise+GPR-fold for
    `vred{and,or,xor}b`.
- Extended `arm64/pair.py`'s `_PURE_STOP_OPS` to include all `is_vred(op)` reductions.

### 6.4 Auto-Vectorizer (`paal/qbe/opt/vect.py`) & `paal/tools/c` Integration
- **`vect.py`:** Infers a uniform `elem_bytes` (`8`, `4`, or `1`) across all loads/stores in `@L`, computing
  `VF = vbytes // elem_bytes` (`2/4/16` on SSE2/NEON; `4/8/32` on AVX2):
  - Rejects mixed element widths (`'mixed element widths in loop'`), unsupported 16-bit accesses, `mul` on `w` when
    `not target.has_vmulw`, and un-truncated widening 8-bit sums (e.g. `int s += u8[i]`).
  - Handles 32-bit `load`/`loadsw`/`loaduw`/`storew`/`stores`, 8-bit `loadub`/`loadsb`/`storeb`, `_KVPASS` pass-through
    for `extub`/`extsb` inside 8-bit loops, wrapped 8-bit `extub`/`extsb` reductions (e.g. `uint8_t`/`int8_t` `+=`),
    and GVN-unwrapped `u8` bitwise reductions (`&=`, `|=`, `^=` with `extub(t_red)` pre-masking in `@M`).
- **`paal/tools/c/`:** Wired `-mavx2`/`-mno-avx2` in `args.py` (with `-march=native` picking up `CPU_CAP_AMD64_AVX2`
  automatically), forwarded `CPU_CAP_AMD64_AVX2` in `backend/qbeimpl.py`, and added `--cpu-caps` to `cli.py`.
- Regenerated `paal/qbe/_dataclasses.py`.

### 6.5 Verification (Phase 3)
- `paal/qbe/tests/test_vec_codegen.py` + `paal/qbe/tests/test_vect.py` + `paal/tools/c/tests/test_vectorize.py` +
  `paal/tools/c/tests/test_args.py` (**223 passed**, 0 failed, 0 skipped):
  - Dual-path (`emitfn` vs `asmemitfn`) byte-identity across all 6 binary targets (`amd64_sysv`, `amd64_apple`,
    `amd64_sysv_avx2`, `amd64_apple_avx2`, `arm64`, `arm64_apple` x `textonly=False/True`), `vmulw` parity, and
    `amd64_win(avx2=True)` codegen.
  - `reuse_slots` width-8 (`vbytes=32`) narrow & wide coloring tests (`prefer_high=False/True`).
  - Live native `amd64` SSE2 + AVX2 256-bit JIT execution (synthetic `i32`/`f32`/`i8`/`vmulw`/34-live `ymm` spills/
    call-across-`ymm` + `vzeroupper`; full `t2.ssa`/`bench.ssa` matrix at `VF=4`; full `NARROW_IL` 32/8-bit matrix
    across 16B & 32B overlap windows).
  - Live `qemu-aarch64` NEON execution of synthetic and auto-vectorized 32/8-bit kernels (including `dot_i32` `mul` +
    `addv s`, `red_u8` `addv b` + `umov`, `red_i8`, and overlapping buffers).
  - End-to-end `paal/tools/c` tests for `int`/`float`/`uint8_t`/`int8_t` + `-mavx2`/`-mno-avx2` across SSE2, AVX2,
    and ARM64 NEON, including live native SSE2 and AVX2 execution.
- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, 100% `[unchanged]` `gen`, `flake8`, `mypy` across 1,559 source files,
  all 7 `precheck`s).
- `./python -m pytest paal/qbe paal/asm paal/tools/c paal/hir/vault/tests/test_portable_bundle.py -q -n 16`:
  **2,782 passed**, 210 skipped, 7 xfailed, 0 failed.

---

## 7. Phase 4: Extended QBE/C Loop Coverage & Python JIT Auto-Vectorization (Done)

Phase 4 expanded QBE auto-vectorization to cover real-world C and Python loop shapes (16-bit elements, unary `neg`/`sqrtd`,
constant shifts, integer/FP `min`/`max`/clamp, and 32-bit `KW` / pointer induction variables) and wired end-to-end
auto-vectorization through the Python JIT (`paal/hir` -> `paal/mir` -> `paal/qbe` + Vault relocation).

### 7.1 QBE Extended Loop Coverage (`paal/qbe/`)
- **16-bit (`elem_bytes == 2`) SIMD ops & codegen:**
  - Added `vsplath`, `vaddh`, `vsubh`, `vmulh`, `vshlh`, `vshrh`, `vsarh`, `vredaddh`, `vredandh`, `vredorh`, `vredxorh`,
    `vsminh`, `vsmaxh`, `vuminh`, `vumaxh` to `paal/qbe/ir/ops.py` (regenerated `paal/qbe/_dataclasses.py`).
  - Lowered and emitted across `amd64` SSE2 (`paddw`/`psubw`/`pmullw`/`psllw`/`psrlw`/`psraw`/`pminsw`/`pmaxsw`,
    baseline-safe unsigned min/max via sign-bit bias + `pminsw`/`pmaxsw`, and `pshuflw`/`psrldq` tree reductions),
    `amd64` AVX2 (`vpbroadcastw`, `vpaddw`, `vpsubw`, `vpmullw`, `vpsllw`, `vpsrlw`, `vpsraw`, `vpminsw`/`vpmaxsw`/
    `vpminuw`/`vpmaxuw`, `vextracti128` reductions), and `arm64` NEON (`dup v.8h`, `add`/`sub`/`mul`/`shl`/`ushr`/`sshr`/
    `smin`/`smax`/`umin`/`umax`/`addv h` + `umov`).
- **Unary `neg` / `sqrtd`, constant shifts, and integer/FP `min`/`max`:**
  - Added `vnegd`, `vnegs`, `vnegl`, `vnegw`, `vnegh`, `vnegb`, `vsqrtd`, `vshl*`/`vshr*`/`vsar*`, and `vsmin*`/`vsmax*`/
    `vumin*`/`vumax*`/`vmin*`/`vmax*` across `amd64` SSE2, `amd64` AVX2, and `arm64` NEON (both `emit.py` and
    `asmemit.py`, preserving exact byte identity and zero SSE4.1 requirements on baseline SSE2).
  - Updated `paal/qbe/regalloc/rega/state.py` to allocate temporary vector registers cleanly for 3-operand/unary vector
    sequences and updated `paal/qbe/arch/amd64/isel/matchers.py` and `paal/qbe/arch/arm64/isel/selector.py`.
- **32-bit `KW` & pointer induction variables (`paal/qbe/opt/vect.py`):**
  - Generalized IV discovery in `vect.py` to recognize 32-bit `KW` counters (`extsw`/`extuw` address scaling, signed and
    unsigned bounds) and pointer-increment IVs (`p = phi @P p0, @L p1; p1 = add p, elem_bytes` with pointer comparison
    or separate trip counter), as well as `sel`-based integer `min`/`max`/clamp idioms and `--vectorize-fast-math` FP
    min/max diamonds (`_match_fp_diamond`).
  - Added an O(B) `has_candidate_loop(fn, fast_math=...)` pre-check in `vect.py` / `driver.py` so functions without a
    self-loop (or fast-math diamond loop) skip `ensure_use_lists('before_vect')` altogether (while keeping `-dv`
    diagnostics intact when `DebugFlags.vect` is enabled).

### 7.2 Python JIT Auto-Vectorization (`paal/mir/`, `paal/hir/`)
- **MIR + Worker + Vault + Runtime wiring:**
  - `paal/mir/backend.py`: wired `CPU_CAP_AMD64_POPCNT` and `CPU_CAP_AMD64_AVX2` in `_qbe_target`, pre-populated all
    4 cached `amd64` `Target` variants on the clean thread in `_ensure_backend_loaded('amd64')`, and threaded
    `vectorize: bool = False`, `vectorize_fast_math: bool = False` through all public and internal entrypoints.
  - `paal/mir/stage.py`, `paal/hir/vault/worker.py`, `paal/hir/vault/mirrewrite.py`, `paal/hir/vault/reloc.py`: threaded
    `cpu_caps` (POPCNT + AVX2) and `vectorize`/`vectorize_fast_math` through `Stage`, `WorkerStage`, `RelocPoolStage`,
    subprocess IPC, and relocatable Vault compilation, pre-populating targets in `_warm_inproc_backend`.
  - `paal/hir/runtime/compiling.py`: enabled `vectorize=tier.speculates` (with `vectorize_fast_math=False` to guarantee
    100% IEEE-754 bit-exactness) for normal, `_fl` frameless, and `_ub` unboxed Tier-2 variants.
- **`ByteArrayItem` & `StoreByteArrayItem` hoisting (`paal/hir/`):**
  - Extended `StoreByteArrayItem` with `val_fits` and optional hoisted `(ArrayBuf('ba'), ArrayLen)` args in
    `paal/hir/ir/ops.py` and `verifyrules.py`, hoisted `bytearray` views in `paal/hir/passes/hoisting/core.py`
    (`_hoist_bytearray_views`) and `arraylocks.py`, added `_range_store_bytearray_item` in `passes/rangerules.py`, and
    lowered hoisted `ByteArrayItem`/`StoreByteArrayItem` to fast `cultl` + `loadub`/`storeb` with `emit_array_slow_guard`
    in `paal/hir/lowering/builtins/bytes.py`.
- **HIR Loop Strip-Mining (`paal/hir/lowering/stripmining.py`):**
  - Added `paal/hir/lowering/stripmining.py` (`STRIP_CHUNK = 4096`), integrated via `no_direct_phis` in `mirstate.py`,
    `emit_jump` hooks (`by_pre`, `by_backedge`) in `context.py`, and `mirlowering.py`.
  - Strip-mines eligible 2-block `VirtualRangeIter(start, stop, ConstInt(1))` loops over mutex-locked `array.array`
    (`'d'`, `'i'`, `'I'`, `'B'`) and `bytearray` while leaving the original `hdr` + `body` + `BackEdge` 100% intact
    (zero duplicated `BackEdge`/`FrameState`), emitting `sm_guard -> sm_outer -> sm_inner -> sm_after -> hdr -> body ->
    (sm_ok ? sm_outer : hdr)`.
  - Tracks exact integer value domains (`_DOM_U8`, `_DOM_U32`, `_DOM_S32`, `_DOM_MOD8`, `_DOM_MOD32`) and supports
    elementwise ops, `FloatBinary` (`+`, `-`, `*`, `/` with invariant non-zero divisor guard), `FloatNeg`,
    `IntWideChain(wrap_u64)`, `IntBinary` (`u32_wrap`, bitwise, `min`/`max`/clamp, `rshift`), wrapped 32/8-bit
    `add_wrap` reductions (emitting `extub` on width-1 recurrences), bitwise `and`/`or`/`xor` reductions with exact
    outer-fold extension, dead-in-body `last_val` phis (with disjoint-buffer guards), and non-const invariant range
    guards in `sm_guard`.
  - Added `paal/hir/tests/test_autovec.py`: verifies real AVX2 (`%ymm`), SSE2, and ARM64 NEON (`.2d`/`.4s`/`.16b`)
    emission across 15+ Python loop shapes, `via_text=True` (`ssacheck` + dual-path byte identity), edge lengths
    `0..10000` across `STRIP_CHUNK=4096`, strict IEEE-754 exactness, aliasing, wrong typecodes, exceptions, forced
    leaves (`check(..., leaves=True)`), Vault relocatable compilation, and free-threaded 3.15t concurrency.

---

## 8. Phase 5: 4-Hour 48-Core Fuzz, Soak, and Bug-Hunt Campaign (Done)

Ran a ~4-hour wall-clock campaign across all 48 cores (`2027-01-02 10:48 UTC` to `14:51 UTC`) covering `paal/asm`,
`paal/qbe`, `paal/tools/c`, `paal/mir`, `paal/hir`, Vault relocation, free-threaded 3.15t concurrency, all 18
`paal.tests.fuzz` engine modes, and the full CPython stdlib differential soak.

### 8.1 Campaign Matrix & Verified Results
| Wave | Workload | Scale / Duration (48 cores) | Result |
| :--- | :--- | :--- | :--- |
| 1A | `fuzz_asm_simd.py` (AMD64 VEX/AVX2/FMA3/SSE + ARM64 NEON decode/encode/text round-trip) | 600s, **1,433,802,527** iters (209.9M x64 + 210.5M arm64 decoded) | **0 fails** (after fixing BUG-6) |
| 1A+ | `fuzz_asm_oracle.py` (strict full-operand cross-check vs `llvm-mc`) | **1,536,000** random SIMD encodings (768K x64 + 768K arm64) | **0 errors** |
| 1B | `fuzz_qbe_vect.py` (QBE autovec dual-path ELF/Mach-O/Win64/textonly + SSE2/AVX2 native + batched `qemu-aarch64` NEON) | 26m + 5m post-fix: **~1,050,000** QBE IL loops (**~210,000** ARM64 QEMU NEON loops) | **0 fails** |
| 2A | `paal/tools/c/tests/test_diff_fuzz.py` + `fuzz_c_vect.py` (`-O0`, `-O2 -ftree-vectorize` SSE2/AVX2/`-ffast-math` vs `gcc -O2`) | 20m + 4m post-fix: **51,992** full C programs (~228K+ compiles/links/runs) | **0 fails** |
| 2B | Core QBE IL differential fuzzer (`paal.qbe.tests.fuzz` `--direct`, `--direct --fast`, + `vectorize=True` SSE2+AVX2) | **14,000** arbitrary random QBE IL programs (6K direct + 3K fast + 5K vect) | **14,000/14,000** |
| 3 | `fuzz_hir_vect.py` (Python JIT strip-mining/autovec diff + `via_text` `ssacheck` + Vault reloc + 3.15t MT stress) | 20m + 5m post-fix: **93,145** Python JIT cases (~1.2M calls, ~70K `via_text`, ~15K reloc) | **0 fails** |
| 4A/4B | `paal.tests.fuzz` `run --all-modes` (18 modes), `session` (`--threads --forcing`), `emi`, `dumpling`, `stateful`, `oom`, `test_combined_stress.py` | 48m `run`, 10.5m `session` (200 steps, 19K deopts), 80 EMI, 144 DUMPLING, 2,250 stateful steps, 100 OOM probes | **0 logic/crash findings** (found & fixed BUG-7) |
| 5 | CPython stdlib differential soak (`paal.tools.soak`) | `--full --direct-entries` (**111/111**), cold+warm Vault (**24/24** x2), `--hookless` (**10/10**) | **0 differing** |

### 8.2 Bugs Found & Fixed During Full-Repo Verification and Soak
1. **BUG-1 (autovec):** `paal/hir/vault/reloccommon.py` `_is_bounded_int_table` capped constant tables at 256 entries,
   rejecting QBE's `PIN`/`ISCMP` tables after `O` grew past 256 ops. Raised the bound to 512 and updated
   `paal/hir/vault/tests/test_prepack_refs.py`.
2. **BUG-2 (pre-existing on `master`):** `paal/hir/passes/escape/iters/zips.py`, `paal/hir/lowering/loops.py`, and
   `paal/hir/lowering/termrules.py` checked builtin type membership via `in (...)` instead of identity (`is`), breaking
   metaclass `__eq__` protocols and failing `test_all_eq_and_unhashable_metaclass_protocols` + the AST membership guard.
   Switched all checks to identity (`is`).
3. **BUG-3 (pre-existing on `master`):** `paal/hir/matching/tests/test_tree.py` expected 67 root specs for `lower_core`
   instead of 68 after `FloatIterVal` was added. Updated expected count to 68.
4. **BUG-4 (pre-existing on `master`):** `paal/hir/matching/tests/test_jit.py` left the `'and'` branch of
   `_range_int_binary` unwarmed, leaving 17 `Generic` ops. Added `'and'` warming samples to `RangeCtx`.
5. **BUG-5 (pre-existing on `master`):** `paal/hir/tests/test_zip_rawlist_u32.py` and
   `paal/hir/tests/test_extended_tables_zip_lists.py` invoked offline cross-arch compilation inside live `hir_session`,
   flooding the JIT worker thread and causing 600s timeouts/OOMs. Wrapped offline cross-arch helpers with
   `_rt.set_thread_disabled(True)` / `finally: _rt.set_thread_disabled(False)`.
6. **BUG-6 (pre-existing, found by Wave 1A `fuzz_asm_simd.py`):** `paal/asm/arch/amd64/decoding.py` never checked
   `has_rex` when decoding 8-bit GPR operands 4..7, silently mis-decoding legacy high-byte instructions without REX
   (`%ah`/`%ch`/`%dh`/`%bh`, e.g. `00 e0`, `b4 05`, `c6 c6 9d`, `88 e0`) as `%spl`/`%bpl`/`%sil`/`%dil`. Fixed
   `decode_amd64_instruction` to raise `DecodingError` when `not has_rex` and any decoded register has `needs_rex=True`,
   and added regression test `test_decode_rejects_legacy_high_byte_registers_without_rex` in
   `paal/asm/arch/amd64/tests/test_smoke.py`.
7. **BUG-7 (pre-existing, found by Wave 4A `paal.tests.fuzz --all-modes`):** Multi-worker (`compile_workers >= 2`)
   AB-BA lock-inversion deadlocks with `CleanThreadRunner`:
   - `paal/hir/vault/stubs_cache.py`: `ensure_cached_entry_stubs` held `_STUBS_LOCK` across `run_clean(_load_hit)` and
     `run_clean(_install_miss)` while `try_load_cached_entry_stubs` ran on the clean thread (holding
     `CleanThreadRunner._call_lock`) and blocked on `_STUBS_LOCK`. Fixed by introducing `_STUBS_BUILD_LOCK` outside
     `run_clean` and acquiring `_STUBS_LOCK` strictly inside clean-thread callbacks.
   - `paal/hir/vault/warmup.py`: `warm_vault_loader` and `warm_vault_compiler` held `_WARM_LOCK` across `run_clean(...)`
     while `try_load_clean` called `warm_vault_loader()` directly on the clean thread. Moved `with _WARM_LOCK:` inside
     the clean-thread callbacks.
   - `paal/hir/runtime/warmup.py`: `warm_compiler` held `_entries._STUBS_LOCK` across `run_scratch(_build, _commit)`
     (whose `_commit` runs via `run_clean`). Moved `with _entries._STUBS_LOCK:` inside `_commit`.
   - Verified the previously hanging `hir-reloc-worker` and `hir-reloc-relaxed` reproducers dropped from >45s deadlock
     to ~1.5s, and added permanent regression test `test_multiworker_vault_entry_stubs_and_warmup_no_deadlock` in
     `paal/hir/vault/tests/test_extended.py`.
8. **Upstream CPython 3.15.3t note (found by Wave 3):** Concurrent `array.array` `extend`/`del` resizing + subscript
   access segfaults plain CPython 3.15.3t (`_mi_page_free_collect` <- `PyThreadState_Clear`, 16/16 processes without
   importing `paal`) because `Modules/arraymodule.c` lacks critical-section guards on resize, whereas `bytearray` is
   critical-section guarded (0/16 crashes). Updated `paal/hir/tests/test_autovec.py` to test concurrent `extend`/`del`
   resize on `bytearray` and concurrent fixed-size multi-threaded reads/writes on `array.array`.

### 8.3 Final Verification
- `make fgc`: exit 0 (`fixdocstrings`, `ruff`, all 50 generated files `[unchanged]`, `flake8` 0, `mypy` 0 across 1,562+
  source files, all 7 `precheck`s clean).
- Full repo test suite (`./python -m pytest paal -q -n 48 --dist worksteal`): **6,103 passed**, 216 skipped, 8 xfailed,
  **0 failed** (verified 6,102 passed + 1 `-dv` diagnostic regression fixed in `paal/qbe/driver.py`, followed by
  re-verifying `paal/qbe/tests/test_vect.py` 65/65 passed and final `make fgc` + targeted verification).

---

## 9. Phase 6: Mixed-Width & Widening Loops + Full Python JIT Container & Idiom Coverage (Done)

Extended auto-vectorization vertically across `paal/asm`, `paal/qbe`, `paal/tools/c`, `paal/cpy`, `paal/llpy`, and
`paal/hir` to handle mixed-width / widening / narrowing / conversion / vector-abs / stencil loops, and expanded Python
JIT strip-mining to cover all major numeric/byte containers and idiomatic loop forms.

### 9.1 Mixed-Width, Widening, Narrowing, Convert & Vector-Abs (`paal/asm/`, `paal/qbe/`, `paal/tools/c/`)
- **ASM (`paal/asm/arch/amd64/specs.py`):** Added `cvtdq2pd`, `cvttpd2dq`, `vcvtdq2pd`, `vcvttpd2dq`, `vcvttpd2dqx`,
  and `vcvttpd2dqy`; verified all 78 AMD64 and 29 ARM64 new SIMD encodings byte-for-byte against `llvm-mc`.
- **QBE IR & Backends (`paal/qbe/`):**
  - Added 29 vector ops to `paal/qbe/ir/ops.py` (`vloadzxbw`, `vloadsxbw`, `vloadzxbd`, `vloadsxbd`, `vloadzxwd`,
    `vloadsxwd`, `vloadzxbq`, `vloadsxbq`, `vloadzxwq`, `vloadsxwq`, `vloadzxdq`, `vloadsxdq`, `vloadsd`, `vstorehb`,
    `vstoredb`, `vstoredh`, `vstoreqw`, `vstoreqh`, `vstoreds`, `vabsd`, `vabss`, `vabsl`, `vabsw`, `vabsh`, `vabsb`,
    `vswtofs`, `vstosiw`, `vswtofd`, `vdtosiw`) and updated alias, load, GCM, mem, remat, spill/coldsink, narrow/wide
    stack, AMD64 SSE2/AVX2 isel+emit, and ARM64 NEON pair+emit+asmemit.
  - Generalized `paal/qbe/opt/vect.py` with candidate lane-width selection (`_candidate_lane_widths()`, narrowest valid
    width first with clean retry), sub-lane representation tracking (`_REP_LO32`, `_REP_S32`, `_REP_U32`, `_REP_SU32`,
    `_REP_F32D`, `_REP_F64S`), widening loads, narrowing stores, in-register converts (`i32 <-> f32`, `i32 <-> f64`),
    `_KVEXT` narrow casts in wider lanes, `_prescan_patterns` (`sel` integer min/max/abs, bit-hack integer abs,
    bit-cast FP abs/neg), 32-bit `KW` stencil offsets (`i +/- c`, `-64 <= c <= 64`) with overflow guards in `@G`, and
    full-range disjoint alias checks (with `v_iters <u 1<<56` overflow cap) when `store.mem_bytes != load.mem_bytes`.
  - **Bug caught by Phase 6 fuzzer (`paal/qbe/opt/vect.py`):** When a 64-bit stencil address (`a[i + 1]`) was CSE'd
    with the IV increment (`i1 = add i, 1`, `_KIVN`), `_smap` returned `i + VF` instead of `i + 1`. Separated widened
    IV backedge `q_iv.vnext` (`i + step * VF`) from lazy scalar-step `_smap` emission (`i + step`), adding regression
    coverage in `paal/tools/c/tests/test_vectorize.py`.
- **Tests:** Added live SSE2/AVX2 + guard-byte overwrite + dual-path + ARM64 `qemu-aarch64` NEON tests to
  `paal/qbe/tests/test_vec_codegen.py`, Section 7 to `paal/qbe/tests/test_vect.py`, and mixed-width/widening/abs/stencil
  codegen + live execution tests to `paal/tools/c/tests/test_vectorize.py`.

### 9.2 Python JIT Containers, Iterators & Idioms (`paal/cpy/`, `paal/llpy/`, `paal/hir/`)
- **`array.array('f')`, `'h'`, `'H'` full JIT plumbing:**
  - Extended `ArrayLayout` (`sizeof_c_short`, `sizeof_c_float`), `paal/llpy` (`f32`, `load_f32`, `store_f32`, casts,
    `CH_f` in `ll_array_get_double`/`ll_array_set_double`/`ll_array_set_int`, plus `ll_array_viter_next_double`),
    profiling tags (`ARRAY_FLT`, `ARRAY_INT_H`, `ARRAY_INT_U16`, `ARRAY_FLOAT`), `ArrayDoubleItem`/`StoreArrayDouble`
    `fmt='d'|'f'`, range rules (`u16`/`i16` fits bits), `ArrayBuf` hoisting, and `arraybufs.py`/`arrays.py` lowering.
- **Unboxed `VirtualSeqIter` & `VirtualZipIter` (`paal/hir/passes/escape/iters/{seqs,zips}.py`, `loops.py`):**
  - Added `VirtualSeqIter.unboxed_float` (`array.array('d'|'f')` via `FloatIterVal`), unboxed `VirtualSeqIter(bytes)`
    (`RangeIdx`), `'h'`/`'H'` fast paths in `_viter_array_int_step`, unboxed `Rep.INT`/`Rep.FLOAT` `array.array` slots
    in `VirtualZipIter`, and `CALL_KW` `OperandTypes` profiling + type guards for `zip(a, b, strict=True)`.
- **Upgraded `paal/hir/lowering/stripmining.py`:**
  - Replaced uniform-width bitmask tracking with exact interval arithmetic (`_IntInfo`, trying `Ty.W` first then `Ty.L`
    and supporting mixed int+float `IntToFloat` loops in the same body).
  - **Containers:** `bytes` (`BytesItem`, zero locks), `array.array('d'|'f'|'i'|'I'|'h'|'H'|'B'|'q')` (full 64-bit exact
    non-escaping `'q'` ops), `bytearray`, private unboxed `RawFloatList` & `RawIntList` (`IntListItem`/`IntListStore`),
    and `@dataclass(soa=True)` (`dc.Soa[T]`) column loops AND multi-block guard-chain row loops (`s[i].z = s[i].x + s[i].y`).
  - **Idioms:**
    - `FloatAbs` (`vabsd`) & `IntAbs` (`vpabsw`/`vpabsd`/`vabsl`, rejecting `abs(i32) -> i32` to preserve `OverflowError`),
    - `FloatSqrt` (`math.sqrt`: direct `vsqrtpd` when statically non-negative, or chunk `cltd(x, 0.0)` pre-scan before
      any store to preserve exact `ValueError` index, partial in-place mutation prefix, `-0.0`, and `NaN`),
    - Unwrapped widening Python reductions (`s += ba[i]`, `s += a_h[i]`, `s += a_i[i]`, `s -= ...`) with `sm_outer` s59
      headroom pre-checks (`S59_MAX - STRIP_CHUNK * max_abs`) so BigInt transitions remain 100% exact even with stores,
    - `VirtualSeqIter` (`for x in a:`) and `VirtualZipIter` (`for x, y in zip(a, b[, strict=True]):`) with per-chunk
      deduplicated non-blocking `casb` mutex trylocks + `PyMutex_Unlock` fallback for unlocked `array.array` operands,
    - Constant-offset stencils (`a[i + c]` / `a[i - c]`, `-64 <= c <= 64`) with per-buffer `[cur0 + min_off >= 0,
      end0 + max_off <= len]` guards and hoisted adjusted base pointers in `sm_pre`.

### 9.3 Phase 6 Verification & Microbenchmarks
- **Microbenchmarks (`N = 100,000`, pure CPython 3.15.3t vs PAAL AVX2 JIT):**
  | Kernel | CPython | PAAL AVX2 JIT | Speedup |
  | :--- | ---: | ---: | ---: |
  | `dc.Soa[Vec3]` row loop (`s[i].z = s[i].x + s[i].y`) | 115,896 us | 50.2 us | **2,309x** |
  | `bytes` XOR (`out[i] = bs[i] ^ 0x55`, 32-wide) | 6,037 us | 5.04 us | **1,198x** |
  | 3-point stencil (`out[i] = a[i-1] + a[i] + a[i+1]`) | 23,407 us | 22.93 us | **1,021x** |
  | `zip(bytes, bytes)` XOR widening sum | 4,935 us | 7.96 us | **620x** |
  | `array('h')` C-promoted average (`(a[i] + b[i]) >> 1`) | 16,449 us | 35.21 us | **467x** |
  | Unwrapped widening sum (`s += ba[i]`) | 5,448 us | 12.57 us | **434x** |
  | `array('f')` exact Python f32->f64->f32 add | 12,678 us | 45.83 us | **277x** |
  | `math.sqrt(a[i])` (chunk pre-scan + `vsqrtpd`) | 12,716 us | 259.3 us | **49x** |
- **48-core Phase 6 differential fuzz soak (`fuzz_phase6.py`):**
  - **97,150** randomized C/QBE mixed-width/widening/abs/convert/stencil programs (SSE2, AVX2, ARM64, disjoint +
    partial overlap + in-place RAW): **0 errors** (after fixing the CSE'd `_KIVN` stencil bug above).
  - **2,061,479** randomized Python JIT (`paal/hir`) Phase 6 cases across all containers, idioms, edge lengths,
    exceptions, and `dc.Soa` row loops: **0 errors**.
- **`make fgc`:** exit 0 (all 50 generated files `[unchanged]`, `flake8` 0, `ruff` 0, `mypy` 0 across 1,562 files, all
  7 `precheck`s clean).
- **Full repository test suite (`./python -m pytest paal -q -n 48 --dist worksteal`):** **6,131 passed**, 216 skipped,
  8 xfailed, **0 failed** (verified 6,130 passed + 1 Python 3.15 `ValueError` regex wording fix in `test_autovec.py`,
  followed by re-verifying `make fgc` and all autovec test suites 100% green).




