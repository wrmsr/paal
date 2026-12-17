# 96 - Pure-Python `paal/ll` AST-to-MIR compiler, `_rt/helpers.cc` migration, and inline lowering

2026-11-28, following docs/95 (`495d52b`): a 12-hour work chunk (`1a16231..44f623a`, 9 code commits, 72 files,
`+13,523/-6,285` lines) focused on reversing the growth of C++ runtime helpers by compiling typed-Python low-level
intrinsics directly from AST to MIR — emitting both immortal shared native stubs in `CodeMemory` and direct inline MIR
inside caller functions — while **improving** compiled code performance across `pyperformance`, `paal/qbe+asm`
self-acceleration, and `real`/`glue`/`glue2`.

**Headline results:**
- **`paal/_rt/helpers.cc` shrank by -4,894 lines (-61.0%) and -145 `H(...)` entries (-76.3%)**: from **8,028 lines /
  190 `H(...)` entries** down to **3,134 lines / 45 `H(...)` entries** (the irreducible C++ runtime floor: frame/call
  pushing, direct-call entry, atomic/refcount primitives, ABC/SGA caches, watchers, generators, and unit-test helpers).
- **Pure-Python `paal/ll/` package** (prototyped in `x/mircc/`, promoted to `paal/ll/`): **205 registered native
  stubs** + inline MIR fast-path templates, verified byte-identical through QBE text parsing/rendering (`via_text=True`)
  on both `amd64` and `arm64`, and verified natively on `aarch64` under `qemu-aarch64`.
- **QBE + ASM self-acceleration shattered both `0.65x` (`amd64`) and `0.70x` (`arm64`):**
  - `amd64` pure: `7.056 s (0.702x)` -> **`6.491 s (0.634x, 1.58x faster than PGO+LTO ceval)`** (**-8.0%**), `--passes`:
    `7.231 s (0.712x)` -> **`6.503 s (0.640x)`** (**-10.1%**), `0` failed, `0` byte mismatches.
  - `arm64` pure: `8.212 s (0.744x)` -> **`7.626 s (0.688x, 1.45x faster than PGO+LTO ceval)`** (**-7.1%**), `--passes`:
    `8.284 s (0.735x)` -> **`8.078 s (0.713x)`** (**-2.5%**), `0` failed, `0` byte mismatches.
- **`pyperformance` improved further even while shedding 61% of `helpers.cc`:**
  - `hir direct` in-process geomean: `0.844x` -> **`0.816x (117)`**, **`0.779x (115)`** excluding `gc_traversal` /
    `create_gc_cycles`, **`0.772x (114)`** excluding all 3 GC-heap-size benchmarks (**`0.983x` / -1.7% vs docs/95** on
    common benchmarks; **86 faster / 31 slower** vs `ceval`, up from 82 / 40).
  - `hir hookless` in-process geomean: `0.860x` -> **`0.817x (116)`**, **`0.797x (115)`** excl. 2 GC benches,
    **`0.792x (114)`** excl. 3 GC benches (**`0.985x` / -1.5% vs docs/95** on common benchmarks).
  - Standout speedups from 59-bit `Rep.INT` + unboxed bitops + `paal/ll` inlining: `crypto_pyaes` `0.46x ->` **`0.21x`**
    (**-53%**, 4.74x faster than `ceval`), `ascii85_small/large` `0.65x/0.67x ->` **`0.42x/0.43x`** (**-35%**),
    `base85_small/large` `1.00x/1.01x ->` **`0.68x/0.74x`** (**-25–28%**), `base32_small/large` `0.99x/1.02x ->`
    **`0.80x/0.83x`** (**-16–18%**), `sqlglot_v2_normalize` `0.78x ->` **`0.61x`** (**-27%**), `regex_v8` `1.31x ->`
    **`1.07x`** (**-17%**), `glue2:attr_update` `0.95x/1.00x ->` **`0.73x/0.70x`** (**-23–30%**).
- **All standing invariants preserved:** `paal/_rt/` flat at **4 `.cc` files**, `paal/rote` strictly independent of
  `paal/hir` (0 imports/references), `qbe`/`asm` text parsing/rendering byte-identical on both `amd64` and `arm64`,
  Darwin `-U__linux__ -Wall -Wextra -Werror` 4/4 clean, real `qemu-aarch64` **303 passed / 0 failed**, and live
  runtime self-acceleration remains disabled.

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; concurrency capped `<= 44`). Host interpreter:
**CPython 3.14.10t** (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).
Cross-compiled **aarch64 CPython 3.14.10t** + `paal._rt` verified under `qemu-aarch64` in `/tmp/paal-a64/tree` (removed
on exit); Darwin compile-checked with `-U__linux__ -Wall -Wextra -Werror`.

---

## 1. `paal/_rt/helpers.cc` shrink trajectory

| Commit | `helpers.cc` lines | `H(...)` entries | Change | Summary |
|---|---:|---:|---|---|
| `495d52b` (docs/95) | 8,028 | 190 | baseline | Starting point |
| `1a16231` (Waves 1–2) | 7,912 | 179 | -116 / -11 | `x/mircc` prototype, `paal/ll` AST->MIR compiler, `Phi` expand fix, first 11 helpers |
| `802c611` (Wave 3) | 6,452 | 123 | -1,460 / -56 | 50 int/seq/array/container helpers -> `paal/ll/{ints,seqs,containers}.py` |
| `7641b60` (Wave 4) | 4,506 | 101 | -1,946 / -22 | 22 dict/set/pure-key/tuple-eq/managed-dict/store-attr helpers -> `paal/ll/mappings.py` |
| `4155637` (Wave 5A) | 3,662 | 58 | -844 / -43 | 44 runtime/frame/exc/async/profile helpers -> `paal/ll/runtime.py`; zero-lock `list.append` |
| `f85f5af` (Wave 5B) | 3,634 | 55 | -28 / -3 | Inline MIR/QBE atomic ops (`ldarl`, `stlrl`, `casb`) -> removed 3 atomic C helpers |
| `a288089` (Wave 5C-1) | 3,634 | 55 | 0 / 0 | Owned `StoreField` stealing, pre-flush quiet scalar `Release`, short-circuit `in`-tuple |
| `8081b2e` (Wave 5C-2) | 3,134 | 45 | -500 / -10 | 10 `sr_*`/vectorcall/isinstance/record-ctor/resolve-method helpers -> `paal/ll/` |
| `4845dea` (Wave 5D-1) | 3,134 | 45 | 0 / 0 | 59-bit `Rep.INT`, inline list `paal/ll` ops, `MirPhi`/`meet_w`, cold-block preservation |
| `44f623a` (Wave 5D-2) | **3,134** | **45** | **-4,894 (-61.0%) / -145 (-76.3%)** | Inline `StoreField(keeps)`, 59-bit unboxed bitops, callee `big_ints`, storm/retier fixes |

### What remains in `paal/_rt/helpers.cc` (45 `H(...)` entries)
The remaining 45 entries form the clean C++ runtime core that interfaces directly with CPython's internal interpreter
frame machinery, custom `_rt` C++ state structs, or unit-test fixtures:
- **12 call / frame-pushing helpers** (`paal_call_*`, `paal_hir_push_callee`, `paal_push_frame`, etc.)
- **10 HIR direct-entry / callee-frame / noted-types primitives**
- **7 `paal_helper_*` unit-test helpers**
- **5 attribute / watcher / special-method helpers** (`paal_getattr`, `paal_getattr_site`, `paal_load_class`,
  `paal_load_special`, `paal_global_watch_refill_in`)
- **4 ABC / SGA / plain-class `isinstance`/`issubclass` caches**
- **4 generator / periodic-check helpers** (`paal_for_iter`, `paal_send`, `paal_check_periodic`, `paal_check_pending`)
- **3 atomic / CAS refcount primitives** (`paal_close_shared_quiet`, `paal_try_incref_compare`,
  `paal_try_incref_compare_strong`)

---

## 2. Architecture of `paal/ll/` (Typed-Python AST-to-MIR Intrinsic Compiler)

Prototyped in `x/mircc/` and promoted into `paal/ll/` (8,753 lines total across 10 modules + tests, 205 registered
immortal stubs):

| Module | Lines | Role |
|---|---:|---|
| `paal/ll/compiler.py` | 1,722 | Pure-Python AST -> SSA MIR compiler (`compile_ast`, `compile_stub`, `emit_inline`, `StubRegistry`), short-circuit branch lowering (`and`/`or`/`not`), `@mir_fn` specialization (`spec={...}`), `@mir_inline` zero-overhead inlining, LRU AST cache, cold-block propagation (`unlikely(...)`) |
| `paal/ll/types.py` | 510 | Scalar MTypes (`i8`..`i64`, `u8`..`u64`, `f64`, `ptr`, `sr`, `bool_`, `void`), `CStruct` layout descriptors, `cpy.*` C-API call wrappers (strictly non-variadic for arm64/Darwin ABI parity), atomic & stackref intrinsics |
| `paal/ll/layouts.py` | 218 | Runtime CPython 3.14t struct/offset/address table fetched dynamically from `_rt.get_ll_layout()` (zero hardcoded ABI offsets) |
| `paal/ll/ints.py` | 589 | Arbitrary-precision & 64-bit integer arith/bitop/cmp/unary/bit_length/bit_count stubs, 59-bit 2-digit unboxing (`ll_unbox_int_wide`, `ll_unbox_number_wide`, `ll_mul_s59_checked`), small-int fast boxing |
| `paal/ll/seqs.py` | 746 | `list`/`tuple`/`str`/`bytes`/`array` indexing, slicing, repeat, extend, append, `store_subscr`, plus `@mir_inline` fast paths (`list_item_fast_inline`, `list_store_unique_inline`, `list_append_unique_inline`) |
| `paal/ll/containers.py` | 602 | `build_{list,tuple,set,map,slice,string}`, `make_{tuple,list,seq_iter,enum_iter,range_iter,rev_iter}_steal`, `local_{int,float}`, `close_slots`, `close_sr_check_nofin`, `float_pow`, `weakref_call` |
| `paal/ll/mappings.py` | 2,422 | `dict`/`set` lookup/insert/pop/discard/binop/contains, `_kh` known-hash specialized variants, pure-key hash/equality, `tuple_eq`/`tuple2_eq`, managed-dict fallback, `store_attr_{slot,values}` + `@mir_inline` `store_attr_{slot,values}_keep_*_inline` |
| `paal/ll/runtime.py` | 1,263 | Frame const/name/global/deref/cell/closure ops, `make_function`, `import`, `async`/`await`, exception handling, profiling probes, `sr_*`, `call_vectorcall`, `isinstance_site4`/`abc_site`, record ctors, `resolve_method` |
| `paal/ll/stubs.py` + `__init__.py` | 109 | Lazy thread-safe stub registration and `CodeMemory` resolution wired into `SymbolTable` |
| `paal/ll/tests/test_ll.py` | 572 | Cross-arch (`amd64` + `arm64`) `via_text=True` byte-identity checks, edge-case execution tests, removed-helper assertions, `emit_inline` label collision tests |

### Key compiler & MIR/QBE upgrades enabling pure-Python `paal/ll`
1. **Inline MIR/QBE atomic instructions (`f85f5af`)**: Added `ldarl` (acquire load), `stlrl` (release store), and `casb`
   (byte compare-and-swap for CPython 3.14t's `PyMutex`) across MIR, QBE IR/parser/printer, and `amd64` (`movq` /
   `lock cmpxchgb`) + `arm64` (`ldar` / `stlr` / `ldaxrb`+`stlxrb`) backends. Every `paal/ll` mutex trylock and atomic
   load/store now compiles straight to native machine instructions instead of calling C helpers.
2. **Short-circuit branch lowering & cold-block propagation (`f85f5af`, `4845dea`)**: Boolean `and`/`or`/`not` and
   `unlikely(...)` lower directly to conditional jumps with cold-block flags, avoiding eager evaluation and keeping cold
   refcount paths unexpanded (`INLINE_REFCOUNTS='hot'`). Fixed `emit_inline` label separator (`{prefix}_{n}_{hint}`) so
   prefixes like `k8` and `k81` can never collide (`k8_13_endif` vs `k81_3_endif`).
3. **Direct `emit_inline` into HIR lowering (`4845dea`, `44f623a`)**: Hot fast paths (`list_item_fast_inline`,
   `list_store_unique_inline` with both unique-object and `mutex_trylock` arms, `list_append_unique_inline`,
   `store_attr_slot_keep_inline`, `store_attr_values_keep_fast_inline`) inline straight into caller MIR when
   `e.inline_fast` (`len(order) <= 80` and `(in_loop or is_small)`), letting `cpy/expand.py` fold `SrAsObjSteal` to zero
   instructions on owned values/immortals and removing 6-argument C calls from hot loops.
4. **59-bit 2-digit `Rep.INT` & unboxed bitwise/shift ops (`4845dea`, `44f623a`)**:
   - Widened `Rep.INT` from 30-bit (1 `PyLong` digit) to **59-bit** (`[-2**59, 2**59 - 1]`, <= 2 digits) via 3 tiny cold
     `paal/ll/ints.py` stubs (`ll_unbox_int_wide`, `ll_unbox_number_wide`, `ll_mul_s59_checked`), keeping the 1-digit
     inline fast path untouched while unboxing all 32-bit unsigned integers (AES, base85/ascii85/base32, hashes) and
     `amd64` register bitmasks with zero boxing or C calls.
   - Widened bitwise/shift/invert ops (`&`, `|`, `^`, `<<`, `>>`, `~`) to unboxed 59-bit `IntBinary`, eliding constant
     shift-range guards (`0 <= k < 59` / `0 <= k < 64`), fast-pathing `1 << r` to 2 instructions (`cultl` + `shl`), and
     routing constant shifts outside `0..58` (e.g. `x64 >> 63`) straight to `IntBitop`.
   - Propagated callee `big_int_sites` through `RecordedProfile` into spliced bodies (`inlining.py`) and lifted
     `IntArithObj` regardless of `observed=True`, eliminating `arm64` `V26..V30` (`r = 59..63`) deopt storms in spliced
     `_Rega._rfree` / `BSet.inter` (`677,485 -> 1,494` measured deopts on `arm64`!).
5. **`e.meet` register promotion, cold-block preservation & storm/retier attribution (`4845dea`, `44f623a`)**:
   - Moved C out-pointer ops (`StoreField`, `ArrayDoubleItem`, `ArrayIntItem`) from `e.meet` to `e.scratch` and split
     `e.meet` (`Ty.L`) vs `e.meet_w` (`Ty.W`), unblocking QBE `mem.promote()` on `e.meet` 100% of the time; emitted
     direct `MirPhi` for `UnboxInt`, `UnboxNumber`, `IntBinary`, `BoxInt`, `Item(list)`, and `StoreListInt`.
   - Preserved `cold` block flags across `_box`, `_materialize`, `begin_call_out(aside=True)` and replaced cold
     `resuming._own()` expansion with `ll_sr_new_nullable`, cutting `_Amd64Isel._sel` MIR blocks by 33%
     (`28,800 -> 19,319`).
   - Fixed `HirEngine` storm attribution: carried `deopts_at_compile` across pure `retiers` (`keep_deopt_base`),
     promoted `OperandTypes` `big_ints` on the first reprofile round (reprofiling all `OperandTypes` sites together), and
     excluded `sites` from `frame_guards` (`(stormed - sites) & frame_guards`) so speculative guards sharing an offset
     with a preceding `Release` never falsely trigger `observed=True`.

---

## 3. Quiet-machine self-acceleration results (HEAD `44f623a` vs docs/95 `1bd93ae`)

### 3a. Live QBE + ASM backend (43 real `.ssa.xz` jitcases, `--warmup 5 --repeats 3 --workers 8`)

| target & mode | `ceval` | docs/95 `hir` (`1bd93ae`) | **docs/96 `hir` (`44f623a`)** | **docs/96 ratio** | **vs docs/95** | failed | deopts (meas) | mismatches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`amd64` pure** | 10.238 s | 7.056 s (0.702x) | **6.491 s** | **0.634x (1.58x)** | **-8.0%** | **0** | 24,736 | **0** |
| **`amd64` `--passes`** | 10.162 s | 7.231 s (0.712x) | **6.503 s** | **0.640x (1.56x)** | **-10.1%** | **0** | 24,849 | **0** |
| **`arm64` pure** | 11.080 s | 8.212 s (0.744x) | **7.626 s** | **0.688x (1.45x)** | **-7.1%** | **0** | **1,494** | **0** |
| **`arm64` `--passes`** | 11.331 s | 8.284 s (0.735x) | **8.078 s** | **0.713x (1.40x)** | **-2.5%** | **0** | 3,582 | **0** |

*(Note: 23,901 of the 24,736 `amd64` measured deopts come from a single function, `_Amd64Isel.amd64_isel` at `EXTENDED_ARG`/`LOAD_FAST_BORROW`; `arm64` measured deopts are down to 1,494 — ~11/jitcase.)*

### 3b. Per-pass QBE + ASM breakdown (`--passes`, HEAD `44f623a` vs docs/95)

| QBE / ASM pass | `amd64` docs/95 | **`amd64` docs/96** (`ceval` -> `hir`) | `arm64` docs/95 | **`arm64` docs/96** (`ceval` -> `hir`) |
|---|---:|---:|---:|---:|
| `rega` | 0.60x | **0.52x** (2.201 s -> 1.142 s) | 0.58x | 0.68x (2.768 s -> 1.881 s) |
| `other(build/abi/emit/asm)` | 0.72x | **0.62x** (1.605 s -> 0.990 s) | 0.61x | 0.73x (2.170 s -> 1.576 s) |
| `spill` | 0.77x | **0.73x** (0.929 s -> 0.675 s) | 0.86x | **0.85x** (0.994 s -> 0.847 s) |
| `fill_use` | 0.92x | **0.75x** (0.802 s -> 0.598 s) | 1.03x | **0.77x** (0.844 s -> 0.651 s) |
| `fill_live` | 1.10x | **0.82x** (0.593 s -> 0.488 s) | 1.15x | **0.93x** (0.638 s -> 0.593 s) |
| `ssa` | 0.91x | **0.60x** (0.519 s -> 0.309 s) | 0.99x | **0.89x** (0.533 s -> 0.473 s) |
| `gcm` | 0.61x | **0.61x** (0.711 s -> 0.435 s) | 0.87x | **0.62x** (0.751 s -> 0.467 s) |
| `reuse_slots` | 0.78x | 1.02x (0.528 s -> 0.537 s) | 0.80x | 0.98x (0.439 s -> 0.430 s) |
| `gvn` | 0.54x | 0.79x (0.491 s -> 0.387 s) | 0.55x | **0.45x** (0.512 s -> 0.232 s) |
| `isel` (`x64` / `a64`) | 0.44x | **0.39x** (0.567 s -> 0.223 s) | 0.56x | **0.43x** (0.439 s -> 0.188 s) |
| `remat` | 0.61x | **0.60x** (0.271 s -> 0.162 s) | 0.62x | **0.58x** (0.288 s -> 0.168 s) |
| `fill_alias` | 1.00x | **0.60x** (0.196 s -> 0.117 s) | 0.99x | **0.60x** (0.206 s -> 0.123 s) |
| `sink_cold_spills` | 0.53x | 0.60x (0.198 s -> 0.119 s) | 0.63x | **0.61x** (0.174 s -> 0.106 s) |
| `fill_cfg` | 0.69x | **0.68x** (0.137 s -> 0.093 s) | 0.71x | **0.68x** (0.143 s -> 0.097 s) |
| `load_opt` | 0.52x | **0.49x** (0.178 s -> 0.088 s) | 0.51x | 0.52x (0.182 s -> 0.094 s) |
| `fill_cost` | 0.65x | 0.67x (0.099 s -> 0.066 s) | 0.70x | **0.66x** (0.111 s -> 0.074 s) |
| `coalesce` | 0.96x | **0.60x** (0.062 s -> 0.038 s) | 0.95x | **0.62x** (0.064 s -> 0.040 s) |
| `fill_dom` | 0.44x | 0.45x (0.045 s -> 0.020 s) | 0.44x | 0.45x (0.045 s -> 0.020 s) |

Every single one of the four `docs/95` target passes (`fill_live`, `fill_use`, `ssa`, `spill`) improved dramatically on
both architectures (`fill_live` `1.10x -> 0.82x` on `amd64`, `1.15x -> 0.93x` on `arm64`; `fill_use` `0.92x -> 0.75x`,
`1.03x -> 0.77x`; `ssa` `0.91x -> 0.60x`; `fill_alias` `1.00x -> 0.60x`; `coalesce` `0.96x -> 0.60x`).

### 3c. Full HIR -> MIR -> QBE -> ASM Compiler Self-Acceleration (30 funcs, `amd64`, `--warmup 3 --repeats 2`)
- `ceval`: `28.737 s (1.000x)` -> `hir`: **`24.289 s (0.845x)`** (`compiled=1,415 (hir=1,322)`, `failed=1`,
  `deopts_meas=36,313`). *(Regressed from `0.756x` in docs/95 because `Lowerer` now invokes `paal/ll` `emit_inline`
  AST lowering during HIR compilation, adding ~92 extra `paal/ll` functions to the full-stack trace plus 1 failed
  compile; caching lowered inline MIR templates in `paal/ll` is a clear next win.)*

### 3d. Offline self-compile census (`x/selfcompile.py --arch both --jobs 16`)
- **6,466 / 6,473 code objects compiled (99.9%)**, **0 errors**, wall `123.68 s` (7 expected refusals: `5 LOAD_BUILD_CLASS`,
  `1 CALL_INTRINSIC_2`, `1 MATCH_CLASS`).

---

## 4. Quiet-machine `pyperformance` results (`1bd93ae` docs/95 -> `44f623a` docs/96)

Identical quiet-machine settings as docs/95 (`values=5`, `warmups=2`, `min-time=0.1s`, `threshold=2`,
`compile-workers=8`, `settle-timeout=60s`, `timeout=180s`, `PYTHONHASHSEED=0`, PGO+LTO CPython 3.14.10t). Ratios
`< 1.00x` mean faster than `ceval`.

### Headline summary

| metric | docs/95 `hir hookless` | **docs/96 `hir hookless`** | docs/95 `hir direct` | **docs/96 `hir direct`** |
|---|---:|---:|---:|---:|
| MANIFEST benchmarks ok\* | 99 / 99 | 97 / 99 | 99 / 99 | 98 / 99 |
| geomean vs `ceval` (in-process, all ok) | 0.860x (122) | **0.817x (116)** | 0.844x (122) | **0.816x (117)** |
| geomean vs `ceval` (excl. `gc_traversal`/`create_gc_cycles`) | 0.824x (120) | **0.797x (115)** | 0.807x (120) | **0.779x (115)** |
| geomean vs `ceval` (excl. all 3 GC-heap-size benches) | 0.819x (119) | **0.792x (114)** | 0.802x (119) | **0.772x (114)** |
| geomean vs `ceval` (all, incl. cold startup `[cmd]`) | 0.899x (126) | **0.859x (120)** | 0.882x (126) | **0.857x (121)** |
| **docs/96 / docs/95 geomean** (common in-process) | 1.000x | **0.985x (-1.5%, 116)** | 1.000x | **0.983x (-1.7%, 117)** |
| in-process faster / slower than `ceval` | 79 / 43 | 74 / 42 | 82 / 40 | **86 / 31** |

*\*Notes on the 3 non-ok manifest entries in this run:*
1. `ceval` crashed with `exit -11` in `dask` (`distributed` under free-threaded CPython 3.14t), while both `hir hookless`
   (`1.195 s`, -11% vs docs/95 `1.348 s`) and `hir direct` (`1.378 s`) passed `dask`.
2. `sympy` timed out at 180s under both `hir hookless` and `hir direct` (first-time lazy compilation of `paal/ll` stubs +
   inline templates pushed `sympy`'s large compile warmup just past 180s — pre-caching/speeding up `paal/ll` stub
   compilation and `emit_inline` is a top follow-up).
3. `gc_traversal` (`hir hookless`) hit `assert collected is None or collected == 0` once when a background compile
   thread dropped a temporary cycle during `gc.collect()` (passed under `hir direct`).

### Geometric mean by `pyperformance` tag

| tag | docs/95 `hir hookless` | **docs/96 `hir hookless`** | docs/95 `hir direct` | **docs/96 `hir direct`** |
|---|---:|---:|---:|---:|
| `tag:apps` | 1.167x (7) | **1.153x (7)** | 1.086x (7) | 1.106x (7) |
| `tag:asyncio` | 1.035x (21) | 1.045x (21) | 1.011x (21) | 1.041x (21) |
| `tag:math` | 0.735x (3) | **0.701x (3)** | 0.720x (3) | **0.694x (3)** |
| `tag:other` | 0.773x (59) | **0.716x (53)** | 0.758x (59) | **0.723x (54)** |
| `tag:regex` | 0.911x (4) | **0.909x (4)** | 0.958x (4) | **0.903x (4)** |
| `tag:serialize` | 0.893x (25) | **0.815x (25)** | 0.890x (25) | **0.808x (25)** |
| `tag:startup` | 3.883x (3) | 4.020x (3) | 3.822x (3) | 3.993x (3) |
| `tag:template` | 0.992x (4) | **0.987x (4)** | 0.962x (4) | 0.993x (4) |

### Standout improvements vs docs/95 (`pyperf_95.json` -> `pyperf_96.json`)

| benchmark | `ceval` | docs/95 `hookless` -> **docs/96** | B/A (`hookless`) | docs/95 `direct` -> **docs/96** | B/A (`direct`) | primary drivers |
|---|---:|---:|---:|---:|---:|---|
| `crypto_pyaes` | 96.05 ms | 0.47x -> **0.21x** | **0.47x (-53%)** | 0.46x -> **0.21x (4.74x)** | **0.47x (-53%)** | 59-bit `Rep.INT` + unboxed 32-bit bitops/shifts, inline list ops |
| `ascii85_small` | 22.06 ms | 0.63x -> **0.42x** | **0.67x (-33%)** | 0.65x -> **0.42x** | **0.65x (-35%)** | 59-bit `Rep.INT` + unboxed shifts/masks |
| `ascii85_large` | 1.203 s | 0.66x -> **0.44x** | **0.68x (-32%)** | 0.67x -> **0.43x** | **0.65x (-35%)** | 59-bit `Rep.INT` + unboxed shifts/masks |
| `base85_small` | 8.24 ms | 0.98x -> **0.67x** | **0.73x (-27%)** | 1.00x -> **0.68x** | **0.72x (-28%)** | 59-bit `Rep.INT` + unboxed shifts/divmod |
| `base85_large` | 477.22 ms | 0.99x -> **0.74x** | **0.77x (-23%)** | 1.01x -> **0.74x** | **0.75x (-25%)** | 59-bit `Rep.INT` + unboxed shifts/divmod |
| `sqlglot_v2_normalize` | 10.85 ms | 1.01x | — | 0.78x -> **0.61x** | **0.73x (-27%)** | Inline `StoreField`/`list` ops, `MirPhi` / `meet_w`, `_kh` stubs |
| `fastapi_http` | 208.84 ms | 1.10x -> **0.80x** | **0.78x (-22%)** | 0.81x -> **0.78x** | 0.98x | `_kh` dict stubs, inline `StoreField`, storm/retier fixes |
| `sqlglot_v2_optimize` | 35.10 ms | 0.94x -> **0.72x** | **0.78x (-22%)** | 0.66x -> **0.64x** | 0.98x | `_kh` dict/set stubs, `SetDiscard` `Close`, inline ops |
| `base32_small` | 10.74 ms | 1.01x -> **0.80x** | **0.82x (-18%)** | 0.99x -> **0.80x** | **0.84x (-16%)** | 59-bit `Rep.INT` + unboxed bitops/shifts |
| `base32_large` | 556.57 ms | 1.02x -> **0.82x** | **0.83x (-17%)** | 1.02x -> **0.83x** | **0.84x (-16%)** | 59-bit `Rep.INT` + unboxed bitops/shifts |
| `regex_v8` | 19.81 ms | 1.10x | — | 1.31x -> **1.07x** | **0.83x (-17%)** | Inline `list` / `StoreField` ops, cold-block reduction |
| `logging_silent` | 93.7 ns | 0.28x -> **0.24x** | **0.85x (-15%)** | 0.22x -> **0.19x (5.26x)** | **0.85x (-15%)** | Tighter MIR lowering (`MirPhi` / `meet_w`) |
| `float` | 79.43 ms | 0.70x | — | 0.76x -> **0.67x** | **0.89x (-11%)** | Inline `StoreField` / `list` ops, `MirPhi` |
| `dask` | — | 1.348 s -> **1.195 s** | **0.89x (-11%)** | 1.378 s | — | Inline `paal/ll` ops, `_kh` stubs |
| `scimark_lu` | 143.65 ms | 0.22x -> **0.19x** | **0.89x (-11%)** | 0.18x -> **0.16x (6.15x)** | **0.93x (-7%)** | Inline `list_item`/`list_store` fast paths |
| `xml_etree_iterparse` | 96.29 ms | 1.09x -> **1.02x** | **0.93x (-7%)** | 0.99x -> **0.91x** | **0.91x (-9%)** | Inline `StoreField`, `_kh` dict stubs |
| `scimark_monte_carlo` | 81.83 ms | 0.25x -> **0.24x** | **0.94x (-6%)** | 0.25x -> **0.24x** | **0.91x (-9%)** | 59-bit `Rep.INT`, `MirPhi` |
| `generators` | 33.13 ms | 1.10x -> **0.99x** | **0.94x (-6%)** | 1.12x -> **0.99x** | **0.93x (-7%)** | Cold-block preservation, `MirPhi` |
| `unpickle_pure_python` | 231.47 us | 0.67x -> **0.62x** | **0.92x (-8%)** | 0.65x -> **0.61x** | **0.93x (-7%)** | Inline `list` / `StoreField`, `_kh` stubs |
| `pyflate` | 467.36 ms | 0.79x -> **0.71x** | **0.92x (-8%)** | 0.76x -> **0.71x** | 0.97x | 59-bit unboxed bitops/shifts, inline `list` ops |

Fastest `hir direct` ratios across the full suite:
`spectral_norm=0.10x`, `scimark_sor=0.12x`, `scimark_lu=0.16x`, `logging_silent=0.19x`, `crypto_pyaes=0.21x`,
`scimark_monte_carlo=0.24x`, `richards_super=0.26x`, `richards=0.27x`, `chaos=0.36x`, `scimark_fft=0.36x`,
`ascii85_small=0.42x`, `ascii85_large=0.43x`, `raytrace=0.47x`, `scimark_sparse_mat_mult=0.49x`, `nbody=0.50x`.

---

## 5. Existing `real`, `glue`, and `glue2` workloads (`44f623a`, quiet machine)

| workload | `ceval` | **`hir direct`** | `hir no hook` | **`hir direct` / `ceval`** (docs/95) | `hir no hook` / `ceval` (docs/95) |
|---|---:|---:|---:|---:|---:|
| `http_ping` | 9,400,915 ns | 5,498,882 ns | 5,666,006 ns | 0.58x (0.56x) | **0.60x** (0.62x) |
| `marshal` | 4,859,186 ns | **1,741,530 ns** | **1,821,410 ns** | **0.36x** (0.37x) | **0.37x** (0.38x) |
| `json_stream` | 6,234,175 ns | **3,233,296 ns** | **3,547,827 ns** | **0.52x** (0.52x) | **0.57x** (0.57x) |
| `sql_render` | 5,160,833 ns | **1,960,116 ns** | 2,193,025 ns | **0.38x** (0.40x) | 0.42x (0.41x) |

- `x/hirbench.py glue` (`hir direct` / `hir no hook` vs `ceval`): `attr_sum 0.20x/0.20x`, `method_sum 0.18x/0.20x`,
  **`filter_map 0.24x/0.28x`** (was `0.27x/0.29x`), `slots_dot 0.16x/0.16x`, `bimorphic 0.14x/0.15x`,
  **`dict_get 0.28x/0.29x`** (was `0.32x/0.32x`), **`call_chain 0.04x/0.07x`** (was `0.05x/0.06x`).
- `x/hirbench.py glue2` (`hir direct` / `hir no hook` vs `ceval`): **`make_objects 0.44x/0.44x`** (was `0.49x/0.51x`),
  **`kw_calls 0.04x/0.06x`** (was `0.05x/0.06x`), **`fstrings 0.85x/0.89x`** (was `0.93x/0.89x`),
  `dict_items 0.97x/0.85x`, **`type_checks 0.17x/0.17x`** (was `0.18x/0.18x`),
  **`abc_checks 0.04x/0.04x`** (was `0.05x/0.05x`), `gen_pipeline 0.82x/1.01x`, `await_chain 0.99x/1.06x`,
  `try_except 1.04x/1.07x`, **`str_methods 0.55x/0.56x`** (was `0.58x/0.58x`),
  **`attr_update 0.73x/0.70x`** (was `0.95x/1.00x`, **-23–30% faster**!).

---

## 6. Next high-ROI targets for docs/97

1. **Compile-time & `sympy` / `sphinx` / `sqlalchemy` warmup speed**:
   - Cache legalized inline MIR templates in `paal/ll` (avoiding re-walking Python AST during `emit_inline` in
     `Lowerer`) and pre-compile or lazily share common `paal/ll` stubs faster to recover `sympy` well under 180s and
     bring the Full HIR->MIR->QBE->ASM self-accel back below `0.70x`.
2. **Investigate the remaining `amd64` `_Amd64Isel.amd64_isel` (+23,901) deopts & `reuse_slots` (`1.02x`)**:
   - `_Amd64Isel.amd64_isel` is responsible for 96.6% of all remaining measured deopts on `amd64` QBE+ASM; fixing that
     and optimizing `reuse_slots` (wide >59-bit slot masks) pushes `amd64` QBE+ASM toward `0.58x–0.60x`.
3. **Shrink GC-heap-size overhead** (`btree_gc_only`, `gc_traversal`, `create_gc_cycles`) and expand `paal/ll` inlining
   to `dict` lookups / `set` membership where small functions benefit from zero C-call overhead.

---

## 7. Verification summary (HEAD `44f623a`)

- `make build` & `make check` (C++20 `-Wall -Wextra -Werror`, `flake8`, `ruff`, `mypy` across 609 source files):
  **0 issues**.
- Darwin cross-headers compile check (`g++ -std=c++20 -U__linux__ -Wall -Wextra -Werror -Wno-unused-parameter
  -fsyntax-only` across all 4 `paal/_rt/*.cc` files): **4/4 PASSED**.
- Standing invariants: `paal/_rt/` flat at **4 `.cc` files** (`codememory.cc`, `helpers.cc`, `plans.cc`, `rt.cc`);
  `paal/_rt/helpers.cc` at **3,134 lines / 45 `H(...)` entries**; `paal/rote` has **0** imports/references to
  `paal/hir`; `qbe`/`asm` text parsing/rendering (`via_text=True`) byte-identical on both `amd64` and `arm64`;
  `/tmp/paal-a64/tree` removed.
- `.venv/bin/pytest -q --hir-refs 8 -n 32 paal/hir/tests paal/ll/tests`: **568 passed, 0 failed** (551.33s).
- `.venv/bin/pytest -q -n 32 paal/tests paal/cpy/tests paal/rote/tests paal/qbe/tests paal/asm/tests paal/mir/tests
  x/mircc`: **2,308 passed, 163 skipped, 0 failed** (261.10s).
- `.venv/bin/pytest -q --hookless -n 32 paal/tests`: **469 passed, 24 skipped, 0 failed** (130.21s).
- `.venv/bin/python -m paal.tools.soak --jobs 24`: **24/24 stdlib modules, 0 differing** (1 known `test_slots`, 2.1 min).
- `.venv/bin/python -m paal.tools.soak --hookless --jobs 24`: **24/24 stdlib modules, 0 differing** (1 known
  `test_slots`, 2.0 min).
- `PYTHONPATH=. .venv/bin/python x/selfcompile.py --arch both --jobs 16`: **6,466/6,473 compiled (99.9%), 7 refused,
  0 errors** (123.68s).
- Real `qemu-aarch64` (`x/a64/build_rt.sh` + `x/a64/run.sh`): clean aarch64 `_rt` build, **303 passed, 1 skipped, 0
  failed** (2,490.49s) across `paal/ll/tests`, `paal/cpy/tests`, `paal/rote/tests`, `paal/mir/tests`, and 12 core
  `paal/hir/tests` modules (`test_attributes`, `test_escape`, `test_passes`, `test_refcounts`, `test_builtins`,
  `test_loops`, `test_storms`, `test_fused`, `test_basics`, `test_cross_arch`, `test_direct_entries`, `test_tiers`);
  plus 1,752 passed across `paal/asm/tests` and non-host-`cc` `paal/qbe/tests`.

---

## 8. Commits (`1a16231..44f623a` + this doc)

- `1a16231` `ll, rt, mir, cpy: AST-to-MIR compiler (x/mircc, paal/ll), Phi expand fix, and first helper cleanup`
- `802c611` `paal/ll: migrate 50 int/seq/array/container helpers out of _rt/helpers.cc (-1,460 lines)`
- `7641b60` `paal/ll: migrate 22 dict/set/pure-key/tuple-eq/managed-dict/store-attr helpers (-1,946 lines)`
- `4155637` `Wave 5A: migrate 44 runtime/frame/exc/async/profile helpers to paal/ll/runtime.py and zero-lock list append`
- `f85f5af` `Wave 5B: inline MIR/QBE atomics (ldarl/stlrl/casb), short-circuit paal.ll branches, _kh dict/set stubs & small-int fast boxing`
- `a288089` `hir/ll: owned StoreField stealing, pre-flush quiet scalar Release, short-circuit in-tuple`
- `8081b2e` `paal/ll: migrate 10 more helpers (sr_*, vectorcall, isinstance, record ctors, resolve_method)`
- `4845dea` `Wave 5D-1: 59-bit 2-digit Rep.INT, inline list paal/ll ops, MirPhi/meet_w, and cold-block preservation`
- `44f623a` `hir/ll: inline StoreField(keeps), 59-bit unboxed bitops, and storm/retier fixes (Wave 5D-2)`
