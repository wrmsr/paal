# 108 - `paal/asm` Performance Optimization

> **Status:** Implemented and verified across `amd64` and `arm64` (CPython 3.15.3t, built with PGO and LTO). All edits are strictly scoped to `paal/asm` (plus standalone benchmark/notes in `x/`). Byte-for-byte output identity is verified across every benchmark, corpus sweep, `via_text=True` comparison, and `llvm-mc` round-trip test.

## 1. Goal & Scope

This work profiled `paal/asm` end-to-end on real QBE-emitted instruction streams across both `amd64` and `arm64`, identified where time actually goes in each layer of the assembler, and executed six targeted optimization waves scoped strictly to `paal/asm`:

1. **In scope:** `paal/asm/` (ARM64 encoder & immediates, ARM64 label branch/literal patches, AMD64 encoder & addressing & `Amd64Memory`, `CodeBuffer` layout & piece slots & AMD64 branch relaxation, ARM64 and AMD64 disassemblers, gas text frontend, and in-memory linkers).
2. **Out of scope (documented separately):** `paal/qbe` and `paal/hir` were intentionally left untouched. Profiling showed that during direct QBE emission (`records_to_code`), ~75-85% of emit+finish time actually lives inside QBE's `asmemitfn` / `pair_block` / `ins_memo` glue rather than `paal/asm` itself; those observations and recommendations are recorded in [`x/asmemit_notes.md`](../../x/asmemit_notes.md).

All standing invariants were preserved across every commit:
- Public APIs, fail-closed validation, and cross-architecture (`amd64` / `arm64`) parity unchanged.
- `via_text=False` and `via_text=True` remain byte-for-byte identical across all jitcases and `llpy` stubs.
- Eager immutable import-time lookup tables keep `paal-scratch` heap-clean (`paal/tests/test_clean.py`).
- Alignment and patch callbacks create no assembler reference cycles (`paal/asm/tests/test_lifetime.py`).

---

## 2. Root-Cause Profiling Findings

Baseline profiling (`963a57e`) against 13 mixed QBE jitcases (12,004 `amd64` instructions / 64,158 B; 13,064 `arm64` instructions / 56,544 B) plus focused micro-benchmarks via `./python x/asmbench.py --repeat 3` surfaced seven distinct bottlenecks inside `paal/asm`:

1. **ARM64 encoder (`45.95 ms`, `3.52 us/insn`) and `encode_logical_immediate` (`5.63 us/call`):**
   - `encode_arm64` linearly scanned `ARM64_SPECS_BY_MNEMONIC[mnemonic]`, calling `f.matches(op)` AND then `f.encode(op)` on every operand (doing the work twice and allocating an `(bits, reloc)` tuple per operand).
   - `encode_logical_immediate` scanned up to 64 bit rotations in a Python loop calling `_rotate_right` on every candidate element size (`O(width)` Python iterations instead of `O(1)` bit math).
2. **ARM64 label branch & literal-pool patches (`arm64 qbe fin = 14.68 ms`, `CodeBuf finish 1k arm64 = 4.43 ms`):**
   - Both `Arm64Assembler._emit_label_branch` and `Arm64TextBackend._emit_label_branch` stored a closure calling full `encode_arm64(mnemonic, (*head, resolve(target) - offset))` at `finish()` time, re-running form selection and operand encoding for every local branch and literal load.
3. **AMD64 encoder (`32.34 ms`, `2.69 us/insn`) and `Amd64Memory` (`1.12 us/obj`):**
   - `encode_amd64` allocated a temporary `kinds: list` and `tuple(kinds)` on every call, ran `ta.cast(...)` at runtime inside `_assemble`, checked `op.needs_rex` in a loop even on 32-bit/16-bit/XMM forms, and assembled instruction bytes via 4-6 separate `bytes +=` concatenations and `.to_bytes(...)` calls.
   - `ImmRole.matches` recomputed bit-shift bounds on every immediate operand.
   - `Amd64Memory.__post_init__` made up to 5 `check.arg` calls and constructed a lambda closure per instance.
4. **`CodeBuffer` layout, piece overhead, and branch relaxation (`finish 1k amd64 = 3.30 ms`, `cascade200 = 2.43 ms`):**
   - `Label`, `_Piece` subclasses, `CodeBuffer`, and `_BranchRelax` lacked `__slots__`, allocating per-instance `__dict__`s across tens of thousands of pieces.
   - `_lay_out()` built `sizes`, `binds`, and `placed` and ran `itertools.accumulate` even on buffers with zero relaxables (all of ARM64) or single-pass small AMD64 functions, and multi-pass relaxation recomputed all offsets from index 0 and re-checked already-widened branches on every pass.
5. **ARM64 (`306.77 ms`, `23.48 us/insn`) and AMD64 (`122.80 ms`, `9.00 us/insn`) disassemblers:**
   - `decode_arm64_word` linearly scanned all 249 rows of `ARM64_DECODE_ORDER` per 32-bit word and built operands with a generator expression calling `find_register` dict lookups.
   - `decode_amd64_instruction` allocated a `seen_prefixes: set` and `op_bytes: list`, recomputed `_mandatory_prefix`, `bytes(enc.suffix)`, `next(...)`, `any(...)`, `DecodeFields`, and `DecodedRm` on every decoded instruction.
6. **Gas text frontend (`amd64 = 232.20 ms`, `arm64 = 196.03 ms`, ~80-85% of `assemble_text`):**
   - `_strip_block_comments`, `_strip_line_comment`, `_split_statements`, `split_head`, and `_split_operands` ran character-by-character Python loops over the entire input, and `split_head` ran twice per line.
   - `eval_int_expression` ran regex tokenization + `_Evaluator` (and threw/caught `_NotAnIntExpression` on every symbolic displacement) even for plain integers like `$0` or `-8(%rbp)`.
   - `Amd64TextBackend.emit` rebuilt an `Indirect`-unwrapping tuple via a generator expression on every instruction.
7. **In-memory linkers (`Amd64Linker.apply = 1.75 us/reloc`, `Arm64Linker.apply = 2.33 us/reloc`):**
   - Both `apply()` methods executed `from ... import ...` inside the per-relocation hot loop; `Arm64Linker.apply` also allocated a scale lookup dict literal per `LDST*_LO12` relocation and sliced/re-encoded 4-byte buffers via `int.from_bytes` / `.to_bytes`.

---

## 3. Optimization Waves (Commits `963a57e` .. `586f830`)

| Wave | Commit | Files | Summary |
|---|---|---|---|
| **Baseline** | `963a57e` | `x/asmemit_notes.md`, `x/asmbench.py` | Recorded QBE-side `asmemitfn`/`pair_block`/`ins_memo` analysis and added reproducible single-threaded benchmark + sha256 byte-identity verifier. |
| **Wave 1** | `20a2157` | `arm64/{immediates,encoding,operands}.py` | Replaced O(width) rotation loop in `encode_logical_immediate` with O(1) bit math (`tz` / bit-inversion) + unrolled `movz_chunk`; added eager per-arity operand-kind index (`_INDEXES`) with single-pass `_ExtraEnc` match+encode closures, pre-extracted `reg_shifts`, and `struct.Struct('<I').pack`; removed `check.arg` + lambda in `Arm64ShiftedImmediate.__post_init__`. |
| **Wave 2** | `4812a46` | `arm64/assembler.py`, `text/backends.py`, `x/asmbench.py` | Pre-encoded ARM64 local label branch and literal-pool instructions into slotted `@ta.final _Arm64BranchPatch` objects via spec-derived `_BRANCH0`/`_BRANCH1`/`_BRANCH_FALLBACK` tables (at `finish()`, only range-checks and ORs the shifted delta into `base_word` via `_PACK_U32`); updated `x/asmbench.py` to keep the 13,064-insn raw ARM64 corpus invariant across patch changes. |
| **Wave 3** | `6c7b4ac` | `amd64/{operands,addressing,encoding}.py` | Replaced `check.arg` + lambda in `Amd64Memory.__post_init__` with direct checks; added `memory_rm_bytes` returning `(rex_xb, modrm_sib_disp, reloc)` in one allocation using pre-bound `struct.Struct` packers and tuple `_LOG2_SCALE`; built eager flat per-arity dispatch tables (`_IDX0`..`_IDX3`) compiling each `(mnemonic, operand-kinds)` entry into specialized encoder closures with precomputed 16-entry `rex_heads` / `opreg_heads`, precomputed `ImmRole` range matchers, `can_need_rex` gating, and zero `ta.cast` calls. |
| **Wave 4** | `d8b8fe3` | `labels.py`, `buffers.py`, `amd64/assembler.py` | Added `__slots__` to `Label`, `CodeBuffer`, `RelaxableItem`, `_Piece` subclasses, and `@ta.final _BranchRelax`; replaced `isinstance` with exact `type(p) is ...` dispatch; added single-pass `_lay_out()` fast path for 0-relaxable (all ARM64) and 0-growth buffers; added `RelaxableItem.is_fixed()` active-set pruning and `first_changed` suffix offset recomputation for multi-pass cascades; packed `_BranchRelax.encode` via `struct.Struct('<Bi'/'<BBi')`. |
| **Wave 5** | `25fa8f1` | `arm64/decoding.py`, `amd64/{registers,addressing,decoding}.py` | Added 256-entry top-byte `_DECODE_BUCKETS` (avg 1.01 specs/bucket) + 32-entry register tuple lookups + arity-unrolled instruction makers for ARM64 decode; added `_PREFIX_BITS` 256-tuple, `_DECODE_1BYTE`/`_DECODE_0F` 256-tuples, 4-bit prefix/rex.w `state_mask`/`state_want` disambiguation, `find_register_table` 16-tuples, `decode_rm_fast`, and specialized per-shape decoders (zero `DecodeFields`/`DecodedRm`/`set`/`list` allocations) for AMD64 decode. |
| **Wave 6** | `586f830` | `text/{lexing,parsing,expressions,amd64ops,arm64ops,backends}.py`, `linking.py` | Replaced char-by-char comment/statement/head/operand loops with C-level `str.find`/`str.split` fast paths; split each line's `(head, rest)` once in `TextAssembler`; added plain-integer and non-int-prefix fast paths in `eval_int_expression`; keyed AMD64 registers by `%reg` and checked ARM64 registers first; eliminated per-instruction `Indirect` generator rebuilds and `tuple(operands)` copies in text backends; hoisted linker enum imports and scale maps and patched buffers in place via `struct.Struct.pack_into`/`unpack_from`. |

---

## 4. Before vs. After Benchmarks

Reproduced with `./python x/asmbench.py --repeat 3` (best of 3, single-threaded, `CPython 3.15.3t, built with PGO and LTO`, Linux x86_64) comparing baseline `963a57e` against final `586f830`. Every output sha256 hash, instruction count, byte length, and checksum matches 100% byte-for-byte.

### 4.1 `amd64` (13 mixed jitcases: 12,004 insns, 64,158 B)

| Benchmark | Baseline (`963a57e`) | Final (`586f830`) | Speedup | Output SHA-256 prefix |
|---|---:|---:|---:|---|
| `assemble_text` | 232.20 ms (19.34 us/insn, 0.28 MB/s) | **80.06 ms** (6.67 us/insn, 0.80 MB/s) | **2.90x** | `0c67722a57317778` (identical) |
| `raw encode` | 32.34 ms (2.69 us/insn, 371k/s) | **12.57 ms** (1.05 us/insn, 955k/s) | **2.57x** | `0f451deba1d26cbb` (identical) |
| `raw decode` | 122.80 ms (9.00 us/insn, 111k/s) | **34.08 ms** (2.50 us/insn, 400k/s) | **3.60x** | round-trip verified |
| `qbe emit+fin` (total) | 64.86 ms (`emit=60.23, fin=4.64, lay=2.28`) | **54.95 ms** (`emit=50.99, fin=3.97, lay=2.41`) | **1.18x** | `0c67722a57317778` (identical) |
| `elf write` | 2.04 ms | 2.04 ms | 1.00x | `aa31ad25df2086d6` (identical) |

### 4.2 `arm64` (13 mixed jitcases: 13,064 insns, 56,544 B)

| Benchmark | Baseline (`963a57e`) | Final (`586f830`) | Speedup | Output SHA-256 prefix |
|---|---:|---:|---:|---|
| `assemble_text` | 196.03 ms (15.01 us/insn, 0.29 MB/s) | **83.74 ms** (6.41 us/insn, 0.68 MB/s) | **2.34x** | `54ba346fd697c9e6` (identical) |
| `raw encode` | 45.95 ms (3.52 us/insn, 284k/s) | **13.34 ms** (1.02 us/insn, 980k/s) | **3.45x** | `5e0e3f12ce0900c2` (identical) |
| `raw decode` | 306.77 ms (23.48 us/insn, 43k/s) | **13.66 ms** (1.05 us/insn, 956k/s) | **22.45x** | round-trip verified |
| `qbe emit+fin` (total) | 125.58 ms (`emit=110.91, fin=14.68, lay=2.35`) | **103.59 ms** (`emit=98.33, fin=5.26, lay=1.70`) | **1.21x** (`fin` **2.79x**) | `54ba346fd697c9e6` (identical) |
| `elf write` | 3.05 ms | 3.04 ms | 1.00x | `419fc1de27c9d0c0` (identical) |

### 4.3 Micro-benchmarks

| Micro-benchmark | Baseline (`963a57e`) | Final (`586f830`) | Speedup | Verification |
|---|---:|---:|---:|---|
| `Amd64Memory` ctor (50k) | 1.122 us/obj | **0.796 us/obj** | **1.41x** | valid |
| `encode_logical_immediate` 64-bit (16k) | 5.628 us/call | **0.494 us/call** | **11.40x** | `sum=49052000` (identical) |
| `CodeBuffer.finish` 1k blocks (`amd64`) | 3.30 ms | **2.34 ms** | **1.41x** | `4917fea9a373d0c6` (identical) |
| `CodeBuffer.finish` 1k blocks (`arm64`) | 4.43 ms | **1.53 ms** | **2.89x** | `37f240f7434ea780` (identical) |
| `CodeBuffer.finish` cascade 200 (`amd64`) | 2.43 ms | **1.77 ms** | **1.37x** | `b60b796c87f10269` (identical) |
| `Amd64Linker.apply` (10k relocs) | 1.746 us/reloc | **0.467 us/reloc** | **3.74x** | `50638a11936efe44` (identical) |
| `Arm64Linker.apply` (10k relocs) | 2.331 us/reloc | **0.681 us/reloc** | **3.42x** | `9c3c2c47d7616835` (identical) |

Note on `qbe emit+fin`: `paal/asm` encoders now run at ~1.0 us/insn (~955k-980k insns/s), and `arm64` buffer finalization dropped 2.79x (`14.68 ms -> 5.26 ms`). Most of the remaining `qbe emit` time (~51 ms on `amd64`, ~98 ms on `arm64`) is spent inside `paal/qbe/{amd64,arm64}/asmemit.py` and `paal/qbe/arm64/pair.py`, where QBE's `ins_memo` already caches repeated encodings and per-instruction Python control flow dominates. See [`x/asmemit_notes.md`](../../x/asmemit_notes.md) for follow-up suggestions on the QBE side.

---

## 5. Verification

All checks were run capped to 8 vcores (`-n 8` / `-j 8` / `RAYON_NUM_THREADS=8`):

- **Static checks across the entire `paal` tree:**
  - `./python -m omdev.py.tools.fixdocstrings -j 8 -X '(?m)^# @omlish-generated$' -X '(?m)^# @omlish-no-fixdocstrings$' -W paal/asm` - clean.
  - `./python -m flake8 -j 8 paal` - clean.
  - `RAYON_NUM_THREADS=8 ./python -m ruff check paal` - `All checks passed!`.
  - `./python -m mypy paal` - `Success: no issues found in 723 source files`.
- **Tests:**
  - `./python -m pytest -q -n 8 paal/asm/text/tests paal/asm/tests paal/hir/vault/tests` -> **532 passed, 6 skipped, 7 xfailed**.
  - `./python -m pytest -q -n 8 paal/asm paal/qbe/tests/test_asmemit.py paal/hir/tests/test_cross_arch.py paal/tests/test_clean.py paal/llpy/tests/test_llpy.py` -> **884 passed, 8 skipped, 7 xfailed** (1 unrelated failure in `test_llpy_lib_cpy_annotations` because `ref/cpython` is an empty directory in this checkout; all `paal/asm`, `test_asmemit`, `test_cross_arch`, `test_clean`, and `llpy` cross-arch assembly tests passed).
- **Scope check:** `git diff --stat f0c72a4..HEAD` touches only `paal/asm/` (20 files), `x/asmbench.py`, `x/asmemit_notes.md`, and this doc.
