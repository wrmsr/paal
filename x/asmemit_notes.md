# Observations & Suggestions on QBE's `asmemit` Layer (`paal/qbe/*/asmemit.py`)

Notes captured while profiling `paal/asm` on CPython **3.15.3t PGO+LTO** (amd64 Linux, single-threaded) on 2026-12-15.
Because QBE and HIR are being worked on separately, this document records the QBE-side findings at the QBE <-> `paal/asm`
boundary (`paal/qbe/asmemit.py`, `paal/qbe/amd64/asmemit.py`, `paal/qbe/arm64/asmemit.py`, and `paal/qbe/arm64/pair.py`).

---

## 1. Measured Cost of `asmemitfn` + `AsmOut.finish` in Real Pipelines

All runs below used the normal direct in-process path (`records_to_code` / `function_to_code`, no asm text) on CPython
3.15.3t PGO+LTO.

| Workload | Total | QBE passes | `asmemitfn` | `AsmOut.finish` | Emit+Finish % | Pure `encode_*` | `encode / qbe_ins` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 43 `jitcases` `amd64` (`fast=False`) | 19.85s | 95.8% | 0.654s (3.3%) | 0.088s (0.4%) | **3.7%** | 0.095s (0.5%) | 15.0% |
| 43 `jitcases` `amd64` (`fast=True`) | 19.82s | 95.4% | 0.727s (3.7%) | 0.096s (0.5%) | **4.2%** | 0.113s (0.6%) | 16.3% |
| 43 `jitcases` `arm64` (`fast=False`) | 22.10s | 93.1% | 1.325s (6.0%) | 0.189s (0.9%) | **6.9%** | 0.221s (1.0%) | 41.9%* |
| 43 `jitcases` `arm64` (`fast=True`) | 22.45s | 92.6% | 1.477s (6.6%) | 0.190s (0.8%) | **7.4%** | 0.244s (1.1%) | 44.7%* |
| 344 `llpy` stubs `amd64` (backend) | 8.48s | 91.1% | 0.648s (7.6%) | 0.063s (0.7%) | **8.4%** | 0.149s (1.8%) | 59.5% |
| 344 `llpy` stubs `arm64` (backend) | 8.88s | 90.7% | 0.710s (8.0%) | 0.114s (1.3%) | **9.3%** | 0.209s (2.4%) | 58.2%* |
| HIR E2E `marshal` (`amd64`, 161 fns) | 32.58s (25.96s BE) | 91.5% BE | 1.863s | 0.156s | **6.2% E2E / 7.8% BE** | 0.425s (1.3% E2E) | 47.6% T1 / 31.1% T2 |
| HIR E2E `http_ping` (`amd64`, 500 fns) | 120.98s (105.88s BE) | 93.2% BE | 6.154s | 0.510s | **5.5% E2E / 6.3% BE** | 1.219s (1.0% E2E) | 35.8% T1 / 25.1% T2 |

\* On `arm64`, `encode_calls` in the jitcases row includes 33,464 branch/literal-pool patch calls inside
`CodeBuffer.finish()` (and 22,489 in `llpy` stubs); emit-only `encode / qbe_ins` is 16.0% on jitcases and 58.2% on
`llpy` stubs.

### Function-size skew (`jitcases`, `fast=False`)

| Size bucket (IL lines) | Cases | `amd64` emit+fin % | `amd64` `encode/qins` | `amd64` µs/qins | `arm64` emit+fin % | `arm64` `encode/qins` | `arm64` µs/qins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| small (`<500`) | 14 | **10.6%** (12.2% T1) | 56.2% | 10.29 | **13.9%** (14.7% T1) | 70.1% | 15.63 |
| med (`500-2k`) | 14 | **7.0%** (8.1% T1) | 34.5% | 7.59 | **10.7%** (13.1% T1) | 56.6% | 13.69 |
| large (`2k-10k`) | 9 | **5.3%** (5.6% T1) | 19.5% | 6.28 | **8.3%** (9.5% T1) | 44.4% | 11.17 |
| huge (`>10k`) | 6 | **3.1%** (3.5% T1) | 10.4% | 5.28 | **6.2%** (6.5% T1) | 38.9% | 11.53 |

On Tier-1 `marshal` (`71` compiles, avg 811 QBE insns/fn), `asmemitfn + finish` is **13.0%** of backend time (`asmemitfn`
12.3%, `finish` 0.7%). As QBE's middle/backend passes get faster, `asmemitfn` will grow proportionally into a ~15-25%+
share on small/medium functions and Tier-1 compiles.

---

## 2. Where the Time Actually Goes Inside `asmemitfn` (`cProfile`, 43 jitcases)

### 2.1 `amd64` (`1.871s` profiled inside `amd64_sysv_asmemitfn` + `AsmOut.finish`)

Top cumulative / own contributors:
- `amd64_sysv_asmemitfn` loop itself: **17.9% own** (`0.334s`) - building bit-packed `ins_memo` keys, dict lookups,
  looping blocks/instructions, emitting terminators.
- `_ref_key`: **6.8% own / 10.6% cum** (`103,990` calls) - resolving `RCON`/`RSLOT`/`RMEM` into hashable memo keys on
  *every* non-reg instruction, including memo hits.
- `_emitins` -> `_emitf` -> `_operand` -> `_emit_ops`: **31.4% cum** (`19,423` calls) - template interpretation,
  `i.copy()` (`18,120` copies, `1.4%`), `_slotless` (`54,934` calls, `1.8%`), `_mem` (`7,413` calls, `3.5%`, including
  `Amd64Memory` construction at `1.12 µs` each), and `encode_amd64` (`10.1%` cum, `0.190s`).
- `asm/buffers.py:finish`: **14.9% cum** (`_lay_out` 8.0%, render 6.9%), plus `CodeBuffer` churn during emit
  (`_BytesPiece.__init__` 2.6% / 24,462 allocs, `ensure_run_data` 3.8%, `bind` 2.8%, `assembler.emit` 5.4% / 22,489
  branches).
- `qbe/asmemit.py:remember`: **1.5% cum** (`18,120` calls).

Key takeaway: **~75% of `amd64` emit+finish time is inside `paal/qbe/amd64/asmemit.py` itself, not `paal/asm`'s
encoder.** Even on an `ins_memo` hit, the outer QBE loop + `_ref_key` + `memo.get(key)` + `run_data.extend(data)` costs
~2.5-4 µs per QBE instruction.

### 2.2 `arm64` (`4.131s` profiled inside `arm64_asmemitfn` + `AsmOut.finish`)

Top cumulative / own contributors:
- **`qbe/arm64/pair.py:pair_block`: 36.7% cum (`1.516s` of `4.131s`!)**
  - `_classify`: 13.2% (`185,314` calls)
  - `_ins_rw`: 8.2% (`77,192` calls)
  - `_resolve_addr`: 5.1% (`85,465` calls)
  - `_is_pure_reg_op`: 3.2% (`65,017` calls)
  - `_is_data_reg`: 2.4% (`113,276` calls)
  - `ref_type`/`ref_val`/`is_reg` calls from `pair.py`: hundreds of thousands of tiny helper calls.
- `arm64_asmemitfn` loop + `_ref_key`: **10.1% own + 4.0% cum** (`89,725` `_ref_key` calls). Note that `arm64_asmemitfn`
  lacks `amd64`'s compact integer-key fast paths for 1-non-reg instructions (`asmemit.py:626-632`), so any instruction with
  an `RSLOT`/`RMEM`/`RCON` allocates a 4-tuple key `((op << 4) | cls, kt, k0, k1)`.
- `_emitins` -> `_loadcon` / `_operand` / `_emitf`: **19.2% cum** (`25,330` calls).
- `asm/arm64/encoding.py:encode_arm64`: **15.1% cum** (`54,217` calls total; 33,464 of those come from `CodeBuffer.finish()`
  re-encoding branch/literal patches).
- `asm/buffers.py:finish`: **14.1% cum** (`_lay_out` 2.7%, render 11.4%).

---

## 3. Specific Observations & Suggestions for QBE's `asmemit` Layer

### Suggestion 1: `ins_memo` is paying a heavy per-hit tax while missing 45-60% on small functions

- **What happens now:**
  - `ins_memo` was originally added in docs/64 as a process-wide workaround because calling `_emitins` + `paal/asm` per
    instruction was slow. Turning it off on 13 mixed jitcases makes `asmemitfn` **2.60x slower on amd64** (`0.061s ->
    0.160s`) and **1.76x slower on arm64** (`0.112s -> 0.196s`).
  - In docs/65, `ins_memo` was moved onto `Context` (fresh empty dict per function compile) to avoid shared global state
    and GC retention.
  - Because real JIT compiles are mostly small-to-medium functions (180-1,000 QBE insns each), the empty-per-function
    memo misses **48-62%** of instructions (`llpy` stubs: 59.5% miss; small jitcases: 56-62% miss; Tier-1 `marshal`:
    47.6% miss).
  - Worse, on every instruction (hit or miss), the loop runs `_ref_key` -> `_slotless` / `_slot` / `con` lookup -> key
    packing -> `memo.get(key)`.
- **Options to consider (once `paal/asm` itself is faster, or alongside QBE work):**
  1. **Direct QBE->bytes fast emitter for the hot ~15 opcodes (or bypassing template strings):**
     In real jitcases, just 5-6 mnemonics (`movq`, `leaq`, `callq`, `testq`, `cmpq`, `movl` on amd64; `ldr`, `mov`, `str`,
     `add`, `blr`, `b`/`cbz`/`b.eq` on arm64) account for **>85% of all emitted instructions**. Emitting common `O.copy`,
     `O.load`, `O.store*`, `O.add`/`sub`/`cmp`/`xtest` directly into `run_data` (a `bytearray`) or via typed direct
     methods on `paal/asm` avoids `_ref_key`, `ins_memo`, `i.copy()`, `_emitf` template walking, `_operand`, and
     `Amd64Memory`/`Arm64MemOffset` object allocation altogether. Pure-Python direct bit-packing on 3.15.3t runs at
     **0.05-0.24 µs/insn** (vs **5.75-16.4 µs/qbe_ins** today) - fast enough that `ins_memo` becomes unnecessary overhead!
  2. **If keeping `ins_memo` short-term:**
     - On **arm64**, port `amd64`'s compact integer key fast paths (currently `arm64/asmemit.py:626-632` allocates a 4-tuple
       for every `RSLOT`/`RMEM`/`RCON` instruction, which is the majority of loads/stores/consts).
     - On **both arches**, avoid calling `i.copy()` unconditionally on every memo miss (`amd64/asmemit.py:730`,
       `arm64/asmemit.py:642`): only ops that mutate `i` (`O.mul`, `O.sub`, `O.div`, `O.copy` slot-to-slot, `+-` 2-addr
       templates, arm64 `_fixarg` / slot-copy) need a copy. Most ops (`load`, `store`, `xcmp`, `xtest`, `call`, `add`
       when `req(i.to, i.arg0)`) never mutate `i`.
     - Notice that `amd64/asmemit.py:292` calls `self._slotless(e.fn.mem[ref_val(ref)], e)` in BOTH `_ref_key` (on every
       `RMEM` check) AND `_mem` (on every miss) - mutating `m.base` in place. Caching slot offset calculation (`_slot`
       is called tens of thousands of times with repeated `e.fp`, `e.fn.slot`, `e.fn.vararg` checks) or precomputing a
       linear `slot_base` / `slot_step` in `_E` removes repeated branching per slot ref.
     - Note on thread-local / worker-local `ins_memo`: a worker-reused memo (bounded, storing only `int -> bytes`, zero
       GC-tracked refs!) would jump small-function hit rate from ~40% to >90% while staying scratch-heap-clean (since
       `int` and `bytes` are non-GC, though the dict itself would have to live on the clean thread or be retired with the
       worker). Still, a direct non-allocating emitter beats caching because it's faster even on a cache miss and has
       zero key-construction cost.

### Suggestion 2: `qbe/arm64/pair.py:pair_block` is 36.7% of `arm64_asmemitfn + finish`

- **Finding:** `pair_block()` runs inside `arm64_asmemitfn` on every basic block (24,500 blocks in jitcases) and spends
  **1.516s** (36.7% of all profiled `arm64_asmemitfn + finish` time, ~2.5% of total arm64 compile time).
- **Why it is expensive:**
  - Calls `pair_block(b.ins, e.fn, lambda r: self._slot(r, e))` allocating a fresh `lambda` per block (24,500 closures).
  - Calls `_classify(ins, fn, slot_fn)` 185k times, `_ins_rw` 77k times, `_resolve_addr` 85k times, `_is_pure_reg_op`
    65k times - each invoking `ref_type()`, `ref_val()`, `is_reg()`, `rtype()` (over 2 million tiny function calls) and
    allocating `_Access` NamedTuples and `MemPair` frozen dataclasses.
  - Runs even on `fast=True` (Tier-1 profiling code)!
  - Also skips `ins_memo` for `MemPair` (`asmemit.py:615-620`), calling `encode_arm64('stp'/'ldp', ...)` directly and
    clearing `run_data = None` on every pair (forcing an extra `ensure_run_data()` on the next instruction).
- **Suggestions:**
  1. **Skip `pair_block` when `ctx.options.get('fast')` is True** (Tier-1 compiles only run a few iterations before
     promoting; pairing `ldp`/`stp` in Tier-1 is pure compile-time cost for zero steady-state benefit).
  2. **Early-out on short blocks (`len(ins) < 2`)** and quick-filter blocks with `< 2` candidate `KL`/`KD` loads/stores
     before building `_Access` tuples or calling `_ins_rw`.
  3. **Inline bit-extraction (`r & 7`, `r >> 3`) and pass `slot_base = 16 + e.padding` directly** instead of a per-block
     `lambda r: self._slot(r, e)` closure; for non-negative `s`, `slot = slot_base + (s << 2)`.
  4. **Emit `MemPair` without resetting `run_data = None`:** `emit('stp'/'ldp', ...)` appends straight into the current
     `_BytesPiece` via `self._put`, so `run_data` is still valid (`buf.ensure_run_data()` is the exact same `bytearray`
     object).

### Suggestion 3: `asmemitfn` calls `self._put(*enc)` which breaks `run_data` caching and re-checks relocations

- **Finding:** In `amd64/asmemit.py:734` and `arm64/asmemit.py:646`, after every memo miss the loop sets `run_data = None`
  even though `_put` appended to the same `_BytesPiece` (never changing `buf._run`). On the very next memo hit it calls
  `buf.ensure_run_data()` again (`31,695` calls in amd64 jitcases, `3.8%` of emit+finish).
- Similarly, in `amd64/asmemit.py:257`, `self._put(*enc)` unpacks `(data, relocs)` and enters `CodeBuffer.put()`, which
  checks `if relocations`, `if (run := self._run) is None`, `type(data) is bytes`, and `run.data += data` on every miss.
- **Suggestion:** Keep `run_data` live across non-branch emissions (only invalidate when calling `buf.bind`, `asm.align`,
  or `asm.emit` for a branch/literal patch), and when `not relocs` append directly via `run_data.extend(data)`.

### Suggestion 4: `asmemitfn` per-block `Label` + `_BindPiece` + `_BytesPiece` allocation

- **Finding:** Look at `arm64/asmemit.py:611` and `amd64/asmemit.py:688`:
  - Both unconditionally call `buf.bind(self._label(b))` for **every single block**, even blocks that are only reached by
    fallthrough (`b.npred <= 1` and only predecessor is the immediately preceding block in layout order).
  - Every `buf.bind(...)` sets `self._run = None` in `CodeBuffer`, splitting the byte stream into a brand-new
    `_BytesPiece()` (with a new `bytearray()` + `list()`) on the very next instruction - **24,462 `_BytesPiece`s** and
    **24,505 `Label` + `_BindPiece` pairs** across the 43 jitcases!
  - On `arm64`, every literal-pool `ldr` (`asmemit.py:375`) also puts a `_PatchPiece` and sets `self._run = None`,
    creating **36,180 `_BytesPiece`s** for 24,500 blocks!
- **Suggestion:**
  - Only bind labels for blocks that are actually jump targets (i.e. referenced by a non-fallthrough `jmp`/`jcc`/`cbz`/
    `tbz`). That cuts `Label` / `_BindPiece` / `_BytesPiece` counts by ~30-50% in both `asmemitfn` and `CodeBuffer`
    (with zero change to emitted bytes or relaxation, because non-targeted blocks never need an offset recorded).
  - Also, `self._labels` is keyed by `nn_id(b)` (calling a helper function `46,908` times, `1.3%`) - indexing a list by
    `b.id` (blocks already have dense `0..fn.nblk-1` ids) eliminates both the helper call and dict hashing.

### Suggestion 5: Pre-compile `_OMAP` templates & remove per-call `_emit_ops` mnemonic normalization

- **Finding:** In `amd64/asmemit.py:240-256`, `_emit_ops` checks:
  - `mnemonic.startswith('lock ')`
  - `mnemonic == 'mov' or mnemonic.startswith('cmov') or mnemonic in ('cvtsi2ss', 'cvtsi2sd')`
  - `_TRUNCATING_MOVS.get(mnemonic)`
  on **every** instruction emitted, even though `_compile()` (`amd64/asmemit.py:177`) already parsed the template once!
- **Suggestion:** Resolve `lock: bool`, `needs_width_suffix: bool`, and `trunc_mask: int | None` once in `_Line` inside
  `_compile()` instead of string-inspecting the mnemonic on every `_emit_ops` call.

### Suggestion 6: `arm64` `_emit_ops` + `pair_block` interaction with `paal/asm` branch patches

- When `paal/asm/arm64/assembler.py` switches from closure + full `encode_arm64` re-encoding to direct fixed-word
  patching (a `paal/asm`-side change), `arm64` `AsmOut.finish` will automatically drop by ~2-3x with zero changes needed
  in `paal/qbe/arm64/asmemit.py`.
- Longer term, if `paal/asm` exposes a fast direct-emit or `CodeBuffer` integer-offset patch API (e.g. a single flat
  `bytearray` with `(patch_offset, kind, target_label)` records for `arm64`, since all `arm64` instructions are fixed
  4-byte width and never relax!), `arm64` `asmemitfn` could write straight into one `bytearray` per function with zero
  `_BytesPiece` splitting at all.

---

## 4. Reproducing These Measurements

All scripts used to generate the numbers above (run single-threaded on CPython 3.15.3t PGO+LTO):
- `jitcases` breakdown: `paal.tools.bench_qbe` cases timed with wrappers around `asmemitfn`, `AsmOut.finish`,
  `CodeBuffer._lay_out`, `CodeBuffer.finish`, and `encode_amd64` / `encode_arm64`.
- `llpy` stubs: all 344 registered stubs in `paal.llpy.stubs.ensure_loaded()`, compiled via `compile_ast` then
  `mir.backend.assemble`.
- Real HIR E2E: `paal.tools.bench_real.REAL_WORKLOADS['marshal']` and `'http_ping'` under
  `paal.install(engine='hir', compile_workers=0)` with wrappers on `hir.runtime.compiling` and `asmemit`.
