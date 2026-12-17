# 92 - Real-workload performance, HIR passes (`ForwardLoads`, `SimplifyCfg`), `qbe` speedups, and `hir` decomposition

2026-11-25, following docs/91 (`174e07c`): a 6-hour performance and structure pass (`174e07c..424ddf3`, 11 commits)
targeting real Java-y, gluey Python workloads (`http_ping`, `marshal`, `json_stream`, `sql_render`) and `paal/qbe`
compile throughput / self-acceleration, while decomposing the largest `paal/hir` modules (`lifter.py` and
`mirlowering.py`), keeping `paal/_rt` flat (4 `.cc` files) and `paal/rote` independent of `paal/hir`, retaining full
`qbe`/`asm` text parsing/rendering, and keeping `arm64`/Darwin first-class (verified on real `qemu-aarch64` and via
`-U__linux__`).

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; concurrency capped `<= 44`). Host interpreter:
**CPython 3.14.10t** (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).
Cross-compiled **aarch64 CPython 3.14.10t** + `paal._rt` tested under `qemu-aarch64` in an isolated detached worktree.

## The short version

1. **`qbe` compile speedup (`fca03d2`, byte-identical output).**
   Replaced linear rega map scans with O(1) indexed structures, added change-tracked pass iterations across
   `copy`/`gcm`/`gvn`/`load`/`spill`/`stack`, and added a `trusted_ir` fast path in `Builder` for compiler-emitted IR:
   `bench_qbe` (43 real JIT cases, 189,867 IL lines) dropped **-8.1%** on `amd64` (`12.951 s -> 11.905 s`) and
   **-10.0%** on `arm64` (`14.280 s -> 12.855 s`), with live self-acceleration of `records_to_code` reaching **0.90x**
   (`amd64`) and **0.89x** (`arm64`) over PGO+LTO `ceval` with byte-identical machine code.
2. **Two new HIR passes (`ForwardLoads`, `SimplifyCfg`) and core pass/lowering wins (`3bf537b`, `297f5fc`).**
   Added `paal/hir/passes/loads.py` (`ForwardLoads`: dominator-tree immutable `Length` CSE plus RPO non-clobbering
   `LoadField`/`StoreField -> LoadField`, `ReadGlobal`, `LoadTupleItem`/`TupleItem`, `TypeOf`, and mutable `Length`
   forwarding with free-threading liveness proofs) and `paal/hir/passes/cfg.py` (`SimplifyCfg`: trampoline threading and
   single-predecessor block merging). Extended `FoldConstants`, `EliminateGuards`, and `HoistInvariants`, added inline
   small-int boxing, immutable-type pointer comparisons, `Callees.arg0_cls` for monomorphic `len`/`bool`, and preserved
   `ints`/`floats` facts across non-looping local phis.
3. **Clean `paal/hir` structural decomposition (`2713375`, zero behavior change).**
   Extracted `Inliner` into `paal/hir/lifting/inlining.py` (2,095 lines; shrinking `lifter.py` from 4,328 to 2,820
   lines) and `CalleeResumer` into `paal/hir/lowering/resuming.py` (731 lines; shrinking `mirlowering.py` from 2,131 to
   1,582 lines) so single-function lifting/lowering stay separated from polymorphic dispatch, CFG splicing, and
   in-body side-exit/resuming machinery.
4. **Compact-ASCII inline string ops and pure `StrSlice` (`4666d47`, `4d408d5`).**
   Inlined compact-ASCII `StrEqual` (0-char length test, 1-char byte load, multi-char ptr/len fast reject), `Item str`
   (ASCII singletons), 128-bit compile-time ASCII bitmask + 1-char `memchr` `Contains str`, and pure `StrSlice`
   (`paal_str_slice` via `PyUnicode_Substring` with zero `PySliceObject` allocation or int boxing).
5. **Direct-entry calls, pure container/attr ops, wrapper fusion, and exception-elision wins (`a4dbf48`..`587df0f`).**
   - Direct-entry `*args`/`**kwargs`/`kwonly`/`CALL_KW`, thread-owned `list` `*args` in `paal_rt_call_ex`,
     `always_inline` on `paal_exec_direct_frame` and `paal_rt_clear_and_pop_frame`, and direct `paal_call_vectorcall`
     dispatch for immutable built-in C types (`int`, `float`, `dict`, `list`, `map`, `enumerate`, `functools.partial`).
   - Pure `ListExtend` (+ `VirtualTuple` expansion to `ListAppend`), pure-key `StoreDictItem`
     (`paal_store_subscr_dict_pure_keep`), `LoadClass`, `MakeBoundMethod` for plain-form `LOAD_ATTR` of Python methods,
     fresh `__slots__` stores in `EliminateGuards._mark_fresh_stores`, 8-way single-word lock-free `paal_getattr_site`,
     and 6-way `Receivers` (`MAX_RECEIVERS = 6`).
   - Fused closure `getattr_(self, name)(*args, **kwargs)` -> `GuardIs` + `ResolveMethod` (with lock-free seqlock
     absent-key cache) + `GuardEmptyDict` + `CallEx(bound=True)` (`bound_self` fast path in `paal_rt_call_ex`, avoiding
     `PyMethod_New`), unspecialized-`Call` splice filtering (stopping `PartTransform.__call__` from paying
     `paal_hir_push_callee`), inline identity-const `Compare(identity_side=...)` (including custom-metaclass markers
     like `_MarkerMeta`/`EndArray`), bound-global `Landing`s (`handler_unseen_globals`), and single-level in-callee
     `KeyError`/`AttributeError` `Landing` elision (closing `state.drops` in `mirlowering._land`, which eliminated all
     `PyTraceBack_Here` in `marshal` and pushed `marshal` to **0.42x / 1.99 ms**).

---

## 1. Quiet-machine benchmark results (`174e07c` -> `424ddf3`)

### Real-world workloads (`x/hirbench.py real --columns 'ceval,hir direct,hir no hook'`, PGO+LTO CPython 3.14.10t)

| workload | baseline `hir direct` (`174e07c`) | final `ceval` | **final `hir direct`** | final `hir no hook` | **`hir direct` / `ceval`** | `hir no hook` / `ceval` | **`hir direct` vs baseline** |
|---|---:|---:|---:|---:|---:|---:|---:|
| `http_ping` | 5,679,373 ns (0.60x) | 9,350,074 ns | **5,481,135 ns** | 5,787,737 ns | **0.59x (1.71x)** | 0.62x | **-3.5%** |
| `marshal` | 2,504,799 ns (0.51x) | 4,725,379 ns | **1,992,133 ns** | 2,153,575 ns | **0.42x (2.37x)** | 0.46x | **-20.5%** |
| `json_stream` | 3,781,879 ns (0.60x) | 6,287,001 ns | **3,614,923 ns** | 3,806,079 ns | **0.57x (1.74x)** | 0.61x | **-4.4%** |
| `sql_render` | 2,616,276 ns (0.51x) | 5,088,170 ns | **2,479,985 ns** | 2,602,454 ns | **0.49x (2.05x)** | 0.51x | **-5.2%** |

`hir direct` settled facts: `{'http_ping': 196, 'marshal': 95, 'json_stream': 31, 'sql_render': 36}` s; 490 `hir` + 636
`hir_first` functions, 7,583 KB generated machine code, **996,620 leaves** (down from 1,505,093 at baseline, **-33.8%**).
`hir direct` now runs **1.71x-2.37x faster than PGO+LTO CPython 3.14.10t `ceval`** across all four real workloads.

### Single-request exact instruction footprint (`x/hirfoot.py <workload> direct`, HEAD `424ddf3`)

| workload | docs/90 (`0530450`) instrs | **final (`424ddf3`) instrs** | cache lines (KB) | pages | funcs entered | `paal _rt` instrs (share) |
|---|---:|---:|---:|---:|---:|---:|
| `http_ping` | 721,376 | **713,385** (-1.1%) | 10,716 (669 KB) | 698 | 153 | 84,930 (11.9%) |
| `marshal` | 415,653 | **345,716** (-16.8%)* | 2,777 (173 KB) | 259 | 38 | 58,595 (16.9%) |
| `json_stream` | — (11,223,924 pre-4E) | **11,000,322** (-2.0% vs pre-4E) | 4,818 (301 KB) | 367 | 49 | 1,577,043 (14.3%) |
| `sql_render` | — (1,039,585 pre-4D) | **996,400** (-4.2% vs pre-4D) | 5,387 (336 KB) | 399 | 84 | 245,507 (24.6%) |

*\*`marshal` single-request `hirfoot` also measured 335,424 (-19.3% vs docs/90) depending on warmup tiering of one cold
helper; `PyTraceBack_Here`, `_PyObject_GenericGetAttrWithDict`, and `_PyEval_FrameClearAndPop` are completely absent
from the top 16 non-JIT functions.*

### `glue` and `glue2` suites (`x/hirbench.py`, quiet machine, PGO+LTO CPython 3.14.10t)

| suite / workload | `ceval` ns | **`hir direct` ns** | `hir no hook` ns | **`hir direct` / `ceval`** | `hir no hook` / `ceval` |
|---|---:|---:|---:|---:|---:|
| `glue` / `attr_sum` | 6,710 | **1,776** | 1,791 | **0.26x** | 0.27x |
| `glue` / `method_sum` | 9,583 | **1,886** | 2,144 | **0.20x** | 0.22x |
| `glue` / `filter_map` | 9,184 | **3,142** | 3,429 | **0.34x** | 0.37x |
| `glue` / `slots_dot` | 16,958 | **3,050** | 3,236 | **0.18x** | 0.19x |
| `glue` / `bimorphic` | 12,854 | **1,867** | 2,099 | **0.15x** | 0.16x |
| `glue` / `dict_get` | 8,809 | **3,135** | 3,099 | **0.36x** | 0.35x |
| `glue` / `call_chain` | 19,587 | **1,390** | 2,109 | **0.07x** | 0.11x |
| `glue2` / `make_objects` | 25,575 | **15,478** | 14,180 | **0.61x** | 0.55x |
| `glue2` / `kw_calls` | 13,246 | **1,046** | 1,201 | **0.08x** | 0.09x |
| `glue2` / `fstrings` | 31,400 | **30,120** | 31,306 | **0.96x** | 1.00x |
| `glue2` / `dict_items` | 4,596 | **3,941** | 3,575 | **0.86x** | 0.78x |
| `glue2` / `type_checks` | 13,354 | **2,841** | 2,820 | **0.21x** | 0.21x |
| `glue2` / `abc_checks` | 140,698 | **6,550** | 41,246 | **0.05x** | 0.29x |
| `glue2` / `gen_pipeline` | 30,960 | **30,650** | 31,173 | **0.99x** | 1.01x |
| `glue2` / `await_chain` | 141,293 | **154,715** | 187,680 | **1.09x** | 1.33x |
| `glue2` / `try_except` | 24,677 | **25,620** | 25,220 | **1.04x** | 1.02x |
| `glue2` / `str_methods` | 22,292 | **13,980** | 13,773 | **0.63x** | 0.62x |
| `glue2` / `attr_update` | 6,764 | **5,152** | 5,712 | **0.76x** | 0.84x |

### `paal/qbe` compile speed & live self-acceleration (43 real JIT cases, 189,867 IL lines)

- **`python -m paal.tools.bench_qbe` (`174e07c` -> `424ddf3`, byte-identical output):**
  - `amd64`: `12.951 s` -> **`11.905 s` (-8.1%)**
  - `arm64`: `14.280 s` -> **`12.855 s` (-10.0%)**
- **Live self-acceleration of `paal.mir.backend.records_to_code` across all 43 `.ssa.xz` jitcases**
  (`paal.install(threshold=20, engine='hir', compile_workers=4, direct_entries=True)`):
  - `amd64`: `10.055 s` (`ceval`) -> **`9.049 s` (`0.90x`, 817,616 B, byte-identical)**
  - `arm64`: `11.298 s` (`ceval`) -> **`10.073 s` (`0.89x`, 718,484 B, byte-identical)**
- **Offline self-compilation (`x/selfcompile.py --pkg paal/qbe paal/asm --arch both --jobs 16`):**
  - **3,172 / 3,178 code objects compiled (99.8%)**, 6 refused (`5 LOAD_BUILD_CLASS`, `1 MATCH_CLASS`), **0 errors**
    (48.21 s wall).

---

## 2. Architecture & pass details

### `paal/hir` pass pipeline (`default_passes()`)

The pass pipeline in `paal/hir/passes/pipelines.py` now runs six passes:
`FoldConstants -> EliminateGuards -> ForwardLoads -> HoistInvariants -> FoldConstants -> SimplifyCfg`.

- **`ForwardLoads` (`paal/hir/passes/loads.py`, 414 lines):**
  1. Dominator-tree preorder CSE of immutable `Length` (`tuple`, `str`, `bytes`, `frozenset`, `range`), valid even
     across arbitrary Python calls because these types have immutable unboxed `Rep.INT` lengths.
  2. Forward RPO intersection across strictly non-clobbering paths (`is_non_clobbering`) forwarding `LoadField`,
     `StoreField -> LoadField` (invalidating only matching offsets on `StoreField`), `ReadGlobal`, `LoadTupleItem`,
     `TupleItem`, `TypeOf`, and mutable `Length` (`list`, `dict`, `set`, `bytearray`). Owned `Rep.REF` values are
     forwarded via `Dup(src)` only while `src` is proven alive on this thread (never closed, released, stolen, or
     overwritten in its local slot), guaranteeing free-threading safety.
- **`SimplifyCfg` (`paal/hir/passes/cfg.py`, 136 lines):**
  Threads empty `Jump` trampolines and merges single-predecessor `A -> B` chains after folding/guard-elimination/load-
  forwarding while preserving all protected blocks (`entry`, `Dispatch` targets, `CalleeFrame.resumed`, `Landing.entry`),
  loop membership (`block.loop`), and HIR's no-critical-edge-into-phi invariant.

### `paal/hir` decomposition (`2713375`)

| File | Before (`174e07c`) | After (`424ddf3`) | Responsibility |
|---|---:|---:|---|
| `paal/hir/lifting/lifter.py` | 4,328 lines | 2,820 lines | Single-function bytecode lifting, SSA construction, local/stack state |
| `paal/hir/lifting/inlining.py` | *(new)* | 2,095 lines | `Inliner`: call dispatch, polymorphic splitting, constructor/bound lifting, CFG splicing |
| `paal/hir/lowering/mirlowering.py` | 2,131 lines | 1,582 lines | `Lowerer`: straight-line HIR -> MIR lowering |
| `paal/hir/lowering/resuming.py` | *(new)* | 731 lines | `CalleeResumer`: spliced-callee frame materialization, cold resuming, in-body call-outs/releases/`ForIter` |

`paal/_rt` remains flat at four `.cc` files (`codememory.cc`, `helpers.cc`, `plans.cc`, `rt.cc`; 11,753 `.cc`/`.hh`
lines total), and `paal/rote` remains strictly independent of `paal/hir` (`paal/hir/tests/test_independence.py`).

### Key runtime & lifting/lowering additions (`a4dbf48`..`587df0f`)

- **Strings (`4666d47`, `4d408d5`):** inline compact-ASCII `StrEqual`, ASCII singleton `Item str`, 128-bit ASCII
  bitmask + 1-char `memchr` `Contains str`, and pure `StrSlice` (`paal_str_slice` -> `PyUnicode_Substring`).
- **Calls & direct entries (`a4dbf48`, `119d02f`, `587df0f`):** fast `*args`/`**kwargs`/`kwonly`/`CALL_KW` direct entry
  in `paal_rt_call_{py,kw_py,vec,ex}`, thread-owned exact-`list` `*args` in `paal_rt_call_ex`, `CallEx(bound=True)` for
  fused closure `getattr_(self, name)(*args, **kwargs)` (with lock-free seqlock absent-key cache in
  `paal_resolve_method`), `always_inline` on `paal_exec_direct_frame` and `paal_rt_clear_and_pop_frame`, unspecialized-
  `Call` splice filter (`mono_ok = any_mono and not has_unspec_call`), and `paal_call_vectorcall` via
  `_rt.immutable_vectorcall` for immutable built-in C types.
- **Attributes, containers & control flow (`64a980a`, `119d02f`, `4d408d5`):** pure `ListExtend` (and `VirtualTuple` ->
  `ListAppend`), pure-key `StoreDictItem` (`paal_store_subscr_dict_pure_keep`), `LoadClass`, pure `MakeBoundMethod`,
  lock-free fresh `__slots__` stores in `EliminateGuards._mark_fresh_stores`, 8-way single-word lock-free
  `paal_getattr_site`, 6-way `Receivers` (`MAX_RECEIVERS = 6`), inline identity-const `Compare(identity_side=...)`
  (guarded with `GuardType` for custom-metaclass markers like `_MarkerMeta`/`EndArray`), bound-global `Landing`s
  (`handler_unseen_globals`), and single-level in-callee `KeyError`/`AttributeError` `Landing` elision (closing
  `state.drops` in `mirlowering._land`).

---

## 3. Validation

| Check / Suite | Result |
|---|---|
| `make build` (`-std=c++20 -Wall -Wextra -Werror -Wno-unused-parameter`) | **Pass** (0 warnings/errors) |
| `make check` (`flake8` + `ruff` + `mypy`) | **0 issues** across 588 source files |
| Darwin `-U__linux__` C++ syntax check (`paal/_rt/*.cc`) | **Pass** (0 warnings/errors across all 4 `.cc` files) |
| `pytest paal/hir/tests --hir-refs 8 -n 32` | **517 passed, 0 failed** |
| `pytest paal/tests paal/cpy/tests paal/rote/tests paal/qbe/tests paal/asm/tests paal/mir/tests -n 36` | **2,300 passed, 163 skipped, 0 failed** |
| `pytest paal/tests --hookless -n 36` | **468 passed, 24 skipped, 0 failed** |
| `python -m paal.tools.soak --jobs 24` (CPython stdlib soak) | **24 modules, 0 differing** (1 known `test_slots`), 2.0 min |
| `x/selfcompile.py --pkg paal/qbe paal/asm --arch both --jobs 16` | **3,172 / 3,178 compiled (99.8%)**, 6 refused, **0 errors** |
| QEMU `aarch64` cross-build (`x/a64/build_rt.sh`) | **Pass** (`ok: aarch64 1`, `_rt.cpython-314t-aarch64-linux-gnu.so`) |
| QEMU `aarch64` pytest (`x/a64/run.sh -n 16`, 14 HIR test modules + `qbe/tests/test_il.py` + `mir/tests`) | **525 passed, 2 skipped, 0 failed** (25m47s) |
| Invariants (`paal/_rt` 4 `.cc` files; `paal/rote` independent of `paal/hir`) | **Verified** |
