# `x/codecache`: Persistent Relocatable Disk Code Cache for `paal`'s HIR JIT

> **Status:** Complete exploratory prototype isolated under [`x/codecache/`](file:///work/git/x/codecache) on branch `hir-codecache` with **zero edits to `paal/`**.
> **Test Environment:** Linux `x86_64` (`amd64` native execution + `arm64` cross-compilation & relocation verification), `CPython 3.14.10t` (free-threaded, built with neither PGO nor LTO — per `paal/docs/68`, ratios against this slower `ceval` flatter the JIT, so we always report both raw times and cached-vs-stock HIR comparisons). All benchmarks and tests constrained to `<= 6` vcores (`<= 8` for concurrent stress).

---

## 1. Executive Summary

`paal` is a Python JIT written in Python (`paal/{hir,qbe,asm,mir,cpy,bytecode,sites}`). To achieve fast compilation throughput, `paal` must JIT-compile itself — yet compiling all **3,833** HIR-supported functions across its 7 compiler packages from scratch costs **1,021.3 CPU-seconds (~17 CPU-minutes)** of stock HIR compilation per process boot.

`x/codecache` solves this by persisting **position-independent, self-validating native machine code**, **process-wide direct-entry/generator stubs**, and **symbolic `ProfileStore` profiles** to local disk, and reloading them safely across processes with independent ASLR, shifted heap/type addresses, and dynamic runtime state. Beyond self-compilation, the exact same mechanism caches and reloads **Python stdlib** and **arbitrary user code** (including standalone `__main__` scripts and dynamically `exec()`'d code).

### Headline Results

| Dimension | Measured Result |
| :--- | :--- |
| **Offline 7-package `paal` census (`amd64`)** | **3,833 / 3,833 (100.0%)** of HIR-compiled functions cached, validated & materialized (**0** `UncacheableError`, **0** `LoadError`, **0** `CacheError`) |
| **Materialize vs. compile speedup** | **0.916 s** total for all 3,833 functions (**0.239 ms/fn**, **1,115x faster** than compiling 1,021.3 CPU-s) |
| **Machine code size (`$__pt` vs. stock HIR)** | **32,641.9 KB** vs. **34,357.7 KB** (**-5.0% smaller `.text`**); with 960.7 KB of patch tables, total RX footprint is still **-2.2% smaller** |
| **Compressed disk footprint (entire compiler)** | **16.5 MB** (`16,920.9 KB` zlib vs. `40,947.4 KB` raw, **41.3%**) |
| **Cross-arch `arm64` census** | **302 / 302 (100.0%)** across `paal.{bytecode,mir,sites}`, **53,436** `Arm64Linker` relocations patched across shifted 48-bit bases (**1.181 ms/fn**) |
| **Entry/generator stub cache (`stubs_cache.py`)** | **216.4 ms -> 0.62 ms** (**351x faster** cold boot, **0** QBE runs, `4.7 KB` on disk, `amd64` + `arm64`) |
| **Live QBE self-compile (all 43/43 jitcases, 189,867 IL lines)** | **99.3% cacheable** (421/424), **100.0% lazy hit rate** (417/417, 0 load failures), **43/43 bit-identical `.text` SHA-256**; cold start **1.38x faster than cold stock HIR** & **1.19x faster than CPython** (`13.11s -> 11.01s`) |
| **Live QBE self-compile (36/36 jitcases, 4-thread parallel preload + dataclass pre-seeding + reloc worker)** | **1.42x–1.59x faster than cold stock HIR** & **1.21x–1.26x faster than CPython**, preload **349–355 ms** (345–350/365 loaded, all dataclass skips eliminated), training `pass1` matches `stock-hir` (`3.66s` vs `3.54s`) |
| **Tight-loop `$__pt` steady-state overhead** | **+1.01%** mean delta across 6 interleaved same-process loops (`HOIST_LOOP_PT_LIMIT=0`, per-block CSE) vs. **+4.37%** for entry-block hoisting |
| **Real `omcore` workloads (4 workloads)** | **98.4%–98.7%** cacheable on `http_ping`/`json_stream` (0 `load_field_no_owner`), **1.17x–2.68x** first-window speedup, **100%** lazy reload hit rate |
| **Python stdlib (12 subsystems) + `__main__` + `exec()`** | **97.9% cacheable** (143/146), **100.0% lazy hit rate** (142/142, 0 load failures), **6/6 (100%)** on standalone `__main__` + `exec()` |
| **Soundness & hygiene** | **24/24** automated tests passing (including 8-process concurrent stress, 500x leak check, shifted-layout rejection + profile-guided fast recompile, worker bit-identity & crash fallback, GC/epoch pruning, post-reload mutations); **0** `ruff`, **0** `flake8`, **0** `mypy` errors |

---

## 2. Architecture Overview

### 2.1 End-to-End Compile, Persist, Validate & Reload Pipeline

```mermaid
flowchart TD
    subgraph P1["Process 1 (Training / Cache Miss)"]
        A["Hot CodeType + Inputs (Profile, Dicts, SitePlans)"] --> B["build_graph() -> HIR Graph"]
        B --> C["_analyze_graph(): Flow Types + RefSymbolizer + ValidationRecords + addr_map"]
        C --> D["RelocatingLowerer(Lowerer): Captures site_words, body_cells, deps, RelocConst versions"]
        D --> E["Pre-legalize Immortal Filter -> legalize() (unmodified paal/cpy)"]
        E --> F["_rewrite_mir_with_patch_table(): Replace addr/ver -> load $__pt+8*i (per-block CSE)"]
        F --> G["Fail-Closed Constant Auditor (/proc/self/maps + safe-imm allowlist)"]
        G --> H["QBE + AsmOut with DataBegin('__pt', .rodata)"]
        H --> I["amd64: link_module(base=0) -> 100% PIC .text | arm64: raw .text + Arm64RelocSpec"]
        I --> J["encode_artifact() (CRC32 + zlib + closed-registry marshal) -> Atomic DiskCacheStore"]
    end

    subgraph P2["Process 2 (Cold Boot Preload or Lazy Reload)"]
        K["DiskCacheStore.load_variants(code_key_hex) under epoch_dir"] --> L["Verify CRC32, Epoch, Code Digest & VariantSpec"]
        L --> M["validate_all(): OpenJ9-Style ValidationRecords (fail-closed)"]
        M --> N["Resolve PatchSlots -> Pack N x 8B $__pt words + Rebuild DepSet / BodyCells / SiteWords / Records"]
        N --> O["arm64 only: patch_arm64_text(base_addr) via Arm64Linker"]
        O --> P["Single CodeMemory alloc: [.text | pad | $__pt .rodata] -> _rt.attach_code() + direct_entry"]
    end

    J -. "Local Disk (~/.cache/.../<epoch>/code/ab/<sha256>.pcc)" .-> K
```

### 2.2 Per-Function Executable Memory Layout

Every cached function is materialized into a **single contiguous `CodeMemory` region** (allocated via `paal`'s existing `CodeMemory` arena, keeping `.text` and `.rodata` strictly adjacent within 32-bit PC-relative reach):

```text
base_addr (64B aligned)
+-------------------------------------------------------------------+
|  .text  (text_bytes, length = pt_offset, 8B-aligned)              |
|                                                                   |
|  amd64: 100% PIC, linked once at base=0.                          |
|         Every relocated 64b addr / 32b version is loaded via:     |
|           movq  __pt+8*i(%rip), %reg    (7 bytes, zero patching!) |
|           movl  __pt+8*i(%rip), %reg32  (6 bytes, zero patching!) |
|                                                                   |
|  arm64: Patched at load time via Arm64Linker against base_addr:   |
|           adrp  xN, __pt_page           (R_AARCH64_ADR_PREL_PG_HI21)|
|           add   xN, xN, #:lo12:__pt     (R_AARCH64_ADD_ABS_LO12_NC) |
|           ldr   xM, [xN, #8*i]          (or ldr wM for u32 tags)  |
+-------------------------------------------------------------------+  <-- base_addr + pt_offset
|  .rodata  ($__pt patch table, N * 8 bytes, little-endian uint64)  |
|    slot[0]:  HelperSlot('Py_IncRef')         -> live dlsym addr   |
|    slot[1]:  ObjAddrSlot(QualnameRef(...))   -> live PyObject*    |
|    slot[2]:  TypeVersionSlot(cls_ref)        -> live tp_version   |
|    slot[3]:  DepSetSlot(0)                   -> fresh DepSet*     |
|    ...                                                            |
+-------------------------------------------------------------------+
```

### 2.3 Package Inventory (`x/codecache/`, 11,665 LOC total, 0 edits to `paal/`)

| File | LOC | Responsibility |
| :--- | ---: | :--- |
| [`epoch.py`](file:///work/git/x/codecache/epoch.py) | 150 | Process-cached 16-hex SHA-256 `current_epoch()` hashing format version, Python/ABI/GIL/arch, `id(True)-id(False)`, `_rt.so` binary, structural C offsets, and all compiler + `x/codecache` `.py` sources |
| [`keys.py`](file:///work/git/x/codecache/keys.py) | 160 | `WeakKeyDictionary`-cached, `PYTHONHASHSEED`-independent, type-sensitive 256-bit `code_digest()` + `VariantSpec` |
| [`refs.py`](file:///work/git/x/codecache/refs.py) | 1,208 | 21 side-effect-free `ObjRef` types, `resolve_ref()`, and HIR-provenance-seeded `RefSymbolizer` with immediate `is` round-trip verification |
| [`validation.py`](file:///work/git/x/codecache/validation.py) | 600 | 15 OpenJ9-style `ValidationRecord` types + `validate_all()`, `extract_c_target()`, `replan_single_record_ctor()`, `ensure_runtime_setup()` |
| [`artifact.py`](file:///work/git/x/codecache/artifact.py) | 483 | 16 `PatchSlot` types, `CachedArtifact`, `HirMetadataSpec`, and CRC32 + zlib + closed-registry C-speed `marshal` primitive-tree codec |
| [`reloc.py`](file:///work/git/x/codecache/reloc.py) | 2,442 | Flow-sensitive CFG type tracker (`_strip_dup`, `IsTypeVersion`, `IsInstance`, `IsSame(phi, Const)`), graph analyzer, `RelocatingLowerer(Lowerer)`, MIR `$__pt` rewriter, `/proc/self/maps` fail-closed auditor, QBE/ASM relocatable emitter |
| [`loader.py`](file:///work/git/x/codecache/loader.py) | 566 | `materialize_artifact()`, `patch_arm64_text()`, `patch_arm64_raw()`, process-cached `_LIVE_HELPERS` `SymbolTable`, live `DepSet`/`BodyCell`/`SiteWords`/`RecordCtor` reconstruction |
| [`stubs_cache.py`](file:///work/git/x/codecache/stubs_cache.py) | 310 | Relocatable disk cache for all 6 process-wide entry & generator-resume stubs (`known`, `found`, `bound`, `vec`, `for_iter`, `send`) for `amd64` + `arm64` |
| [`profiles.py`](file:///work/git/x/codecache/profiles.py) | 310 | Symbolic cross-process `ProfileStore` persistence (`OperandTypes`, `Receivers`, `Callees`, `Executions`) |
| [`store.py`](file:///work/git/x/codecache/store.py) | 269 | Crash-safe atomic `DiskCacheStore` (`<cache_dir>/<epoch>/{code,prof}/ab/<sha256>.{pcc,pprof}`) with lock-free reads, `prune_stale_epochs()`, and `enforce_max_bytes()` LRU eviction |
| [`worker.py`](file:///work/git/x/codecache/worker.py) | 298 | Isolated per-thread relocatable QBE+ASM subprocess worker (`python -m x.codecache.worker`) with bit-identical `amd64`/`arm64` emission, crash fallback, and optional self-accelerated worker cache preload |
| [`engine.py`](file:///work/git/x/codecache/engine.py) | 816 | `CachingHirEngine(HirEngine)`, profile-guided fast recompile on validation miss, `register_engine()`, raw-`__dict__` `collect_module_codes()`, pure-C `_try_preseed_dataclass_keys()`, and free-threaded parallel `preload_modules()` |
| [`__init__.py`](file:///work/git/x/codecache/__init__.py) | 28 | Public API facade |
| `tests/` (5 files) | 2,008 | 24 unit, soundness, HIR feature matrix, cross-arch `arm64`, concurrent stress, stdlib, `__main__`, stub, parallel preload, profile-guided recompile, GC, and worker tests |
| `bench/` (5 files) | 2,017 | Reproducible offline census, live QBE self-compile, full HIR-compiling-HIR, interleaved `$__pt` microbench, real `omcore` workloads, and 12-subsystem stdlib + `__main__` benchmarks |

---

## 3. Core Design Decisions & Empirical Trade-offs

### 3.1 Per-Function `.rodata` Patch Table (`$__pt`) vs. Inline Immediate Patching

A classic AOT/JIT-cache fork is whether to:
1. **Patch inline immediates** inside `.text` at load time (`movabsq $imm64, %reg` on `amd64`, `movz`/`movk` x4 chains on `arm64`), or
2. **Indirect through a per-function adjacent `.rodata` patch table (`$__pt`)** (similar to ELF GOT / HotSpot `AOTCodeCache` constant pools).

We chose **`$__pt`**, and empirical measurement across all 3,833 `paal` functions confirmed it wins on **code size, load latency, portability, and isolation**:

- **Zero load-time `.text` patching on `amd64`:** `link_module(Amd64Linker(), mod, base=0)` resolves every RIP-relative reference from `.text` to the immediately adjacent `$__pt` once at compile time. Loading is a straight `memcpy` of `.text` + packing `N` 8-byte words into `$__pt` — **0.239 ms/fn** across 3,833 functions.
- **5.0% smaller `.text`:** On `amd64`, `movq __pt+off(%rip), %reg` is **7 bytes** (and `movl` is **6 bytes**) versus **10 bytes** for `movabsq $imm64, %reg`. Across all 3,833 `paal` compiler functions, `.text` shrinks from **34,357.7 KB -> 32,641.9 KB (-5.0%)**; even counting all **960.7 KB** of patch tables (avg **32.1 slots/fn**), total executable footprint is **33,602.6 KB (-2.2%)**.
- **Clean `arm64` support without custom instruction patching:** On `arm64`, QBE already emits standard `adrp` + `add :lo12:` + `ldr` sequences targeting `'__pt'`. Saving the `Arm64RelocSpec` records from `AsmOut` and replaying them through `paal`'s existing `Arm64Linker` patched **302/302** functions (**53,436** relocations) cleanly with zero custom bit-twiddling.
- **Zero changes to `paal/qbe` or `paal/asm`:** `$__pt` is lowered as standard QBE `DataBegin('__pt', align=8, section='".rodata"')`.

### 3.2 Per-Block CSE (`HOIST_LOOP_PT_LIMIT=0`) vs. Entry-Block Hoisting (`HOIST_LOOP_PT_LIMIT=4`)

An intuitive hypothesis was that hoisting the top-K loop-referenced `$__pt` slots out of hot loops into `fn.blocks[0]` would eliminate repeated `.rodata` loads. We built a same-process interleaved A/B/C micro-benchmark ([`bench_micro_pt.py`](file:///work/git/x/codecache/bench/bench_micro_pt.py), 45 alternating rounds per loop) comparing identical cloned `CodeType`s compiled with stock HIR, `$__pt` per-block CSE (`pt0`), and `$__pt` entry-block hoisting (`pt4`).

**Empirical result — entry-block hoisting made `amd64` tight loops strictly WORSE:**

| Tight Loop Benchmark (`n=2000`, 45 interleaved rounds) | CPython (ns/iter) | Stock HIR (ns/iter) | `$__pt` `pt0` (ns/iter) | `pt0` vs. Stock | `$__pt` `pt4` (ns/iter) | `pt4` vs. Stock | Stock `.text` | `pt0` `.text` | Slots | `arm64` `.text` | `arm64` Relocs |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `loop_int_arith` | 241.2 | 22.97 | 23.57 | **+2.64%** | 23.22 | +1.11% | 2,094 B | 1,952 B | 21 | 2,040 B | 108 |
| `loop_attr_load` | 137.8 | 8.85 | 8.99 | **+1.58%** | 9.31 | +5.25% | 3,665 B | 3,480 B | 20 | 3,312 B | 124 |
| `loop_poly_dispatch` | 265.7 | 10.75 | 11.43 | **+6.33%** | 12.36 | +15.00% | 11,956 B | 11,408 B | 42 | 10,304 B | 406 |
| `loop_global_and_c` | 180.1 | 62.00 | 62.72 | **+1.16%** | 63.70 | +2.74% | 3,952 B | 3,712 B | 31 | 4,192 B | 206 |
| `loop_alloc_record` | 356.4 | 163.98 | 161.18 | **-1.70%** | 165.46 | +0.90% | 4,196 B | 3,888 B | 31 | 4,000 B | 218 |
| `loop_known_call` | 543.5 | 170.85 | 164.15 | **-3.92%** | 172.95 | +1.23% | 2,243 B | 2,104 B | 22 | 2,336 B | 122 |
| **Mean across 6 tight loops** | — | — | — | **+1.01%** | — | **+4.37%** | — | **-5.8%** | 27.8 | — | 197.3 |

**Why:** On `amd64`, holding 4 pointer/version constants live across an entire loop consumes scarce caller-saved/callee-saved GPRs, forcing QBE's register allocator to spill loop-carried Python values (`loop_poly_dispatch` regressed from +6.33% to +15.00%!). Conversely, with per-block CSE (`HOIST_LOOP_PT_LIMIT = 0`), `$__pt` sits adjacent to `.text` in L1d (~4-cycle load hidden by out-of-order execution), costing just **+1.01%** mean delta across tight loops and negligible/negative delta on real workloads. The sole loop with >3% overhead (`loop_poly_dispatch`, +0.68 ns/iter) comes from 32-bit `tp_version_tag` guards emitting `movl __pt+off(%rip), %r; cmpl %r, disp(%obj)` instead of a single `cmpl $imm32, disp(%obj)` instruction — a clear candidate for selective inline-imm32 patching only if polymorphic dispatch ever dominates a profile.

### 3.3 Epoch Fingerprint & Content-Addressed Storage (`epoch.py`, `keys.py`, `store.py`)

- **Automatic cache bust (`current_epoch()`):** Hashes a format version tag, CPython version/ABI/GIL/arch, `id(True) - id(False)` (catches static singleton layout shifts), the `_rt.so` shared object binary, all non-address fields of `object_layout()`, `entry_layout()`, `type_layout()`, `long_layout()`, `float_layout()`, and every `.py` source file under `paal/{bytecode,cpy,hir,mir,opinfo,qbe,asm,sites}` and `x/codecache`. Any edit to a single pass, lowering rule, or C runtime struct cleanly switches `<cache_dir>/<epoch>/` with zero manual version bumps.
- **Type-sensitive `code_digest()`:** Hashes bytecode, exception table, flags, counts, names, varnames, freevars, cellvars, filename/qualname, and `co_consts` with explicit type tags (so `1` != `1.0` != `True` and `0.0` != `-0.0` via IEEE-754 bytes), independent of `PYTHONHASHSEED`. Cached in a `WeakKeyDictionary` per `CodeType`.
- **Multi-variant atomic store & GC (`DiskCacheStore`):** Stores up to `max_variants` (default 4) `CachedArtifact`s per `code_digest` keyed by `VariantSpec(arch, kind, entry_mode, direct_entries, observed, watched_dicts)`. Reads are completely lock-free; writes use `tempfile` + `os.replace` for POSIX atomicity and crash safety. Corrupted or truncated files fail CRC32 and degrade cleanly to a cache miss. Includes `prune_stale_epochs()` (safely deleting old 16-hex epoch directories while preserving unrelated directories) and `enforce_max_bytes()` (POSIX-safe LRU eviction by `st_mtime`).

### 3.4 Fast Closed-Registry Codec (`artifact.py`, `profiles.py`)

Our initial pure-Python byte-by-byte binary decoder spent **172 ms** decoding 118 artifacts (52,000+ Python method calls in `_read_bytes`/`_i64` per preload). Replacing the wire body with C-speed `marshal.dumps`/`marshal.loads` of a **strict primitive tree** (`tuple | str | int | bytes | bool | None`, verified by CRC32 + zlib before `marshal.loads` and reconstructed exclusively through a closed, static dataclass registry `_from_tree`) cut decode latency by **3x** and removed 143 lines of Python codec boilerplate while forbidding arbitrary object instantiation or code execution.

---

## 4. Soundness Architecture: Fail-Closed Relocatability

The core invariant of `x/codecache` is **fail-closed soundness**: if any object, layout, version tag, or constant in a compiled function cannot be proven relocatable across processes, `compile_relocatable()` refuses to cache it (`UncacheableError`) and falls back to stock `HirEngine`; similarly, if any validation fails on reload, `materialize_artifact()` rejects the artifact (`LoadError`) and triggers normal compilation.

### 4.1 Strictly Side-Effect-Free `ObjRef` System (`refs.py`)

Both symbolization (Process 1) and resolution (Process 2) are forbidden from executing arbitrary user Python (`__getattr__`, `__getattribute__`, descriptors, `__repr__`, `__import__`, or heap scans). Every `ObjRef` is verified immediately at compile time via `resolve_ref(ref, ctx) is obj`.

| Category | `ObjRef` Types (21 total) | Resolution Mechanism |
| :--- | :--- | :--- |
| **Own Code & Builtins** | `CodeSelfRef`, `CodeConstRef(path)`, `CodeNameRef(idx)`, `SingletonRef(name)` | Direct indexing of target `code.co_consts`/`co_names` or fixed CPython singletons (`None`, `True`, `False`, `()`, builtin types/methods, `builtins.__dict__`) |
| **Own & Module Namespaces** | `OwnGlobalsDictRef`, `OwnBuiltinsDictRef`, `OwnGlobalAttrRef`, `ModuleRef`, `ModuleDictRef`, `ModuleAttrRef` | Raw `sys.modules[m].__dict__[name]` / caller's `(globals, builtins)` dicts (zero imports) |
| **Classes, Descriptors & Functions** | `QualnameRef(mod, qname, unwrap)`, `TypeAttrRef(cls, attr, unwrap)`, `ObjTypeRef(obj)` | Raw `type.__dict__['__dict__'].__get__(cls)` traversal; unwraps `classmethod`, `staticmethod`, `property.fget/fset`, `functools.cached_property` via raw C descriptors |
| **Function & Closure Internals** | `FuncCodeRef(fn, digest)`, `FuncDefaultsRef`, `FuncKwDefaultsRef`, `FuncClosureCellRef(fn, idx)`, `CellContentsRef(cell)` | Raw C slots on `FunctionType`/`CellType`; `FuncCodeRef` verifies callee `code_digest` |
| **Containers & Safe C Slots** | `TupleItemRef`, `DictItemRef`, `InstanceSlotAttrRef` | Raw `tuple[i]`, `dict[k]`, and allowlisted C slots (`MethodType.__func__/__self__`, `BuiltinFunctionType.__self__`, `CodeType.co_consts/co_names`, `FunctionType.__globals__/__builtins__`, `typing._SpecialGenericAlias.__origin__`, or raw `object.__getattribute__(obj, '__dict__')[attr]`) |
| **Value Primitives** | `PrimitiveRef(kind, data)` | Exact identity for small ints `[-5..256]` and `sys.intern` strings; value reconstruction (`allow_value=True`) for non-identity numeric/bytes/tuple constants |

### 4.2 OpenJ9-Style Load-Time Validation Records (`validation.py`)

Before patching `$__pt` or exposing machine code, `validate_all()` checks every baked-in compile-time assumption:

| Validation Record (15 total) | Invariant Verified at Load Time |
| :--- | :--- |
| `RuntimeSetupCheck(kind)` | Ensures `abc` (`_rt.abc_counter`) or `partial` (`_rt.setup_partial`) C runtime hooks are initialized |
| `TypeCheck(cls, require_immutable)` | Target resolves to a `type` with live `tp_version_tag != 0` and matching `Py_TPFLAGS_IMMUTABLETYPE` |
| `FieldPlanCheck(cls, attr, plan_kind, offset, valid_offset, ...)` | Re-runs `_rt.plan_instance_attr` / `plan_slot_attr` / `plan_own_value` / `plan_tuple_field` / `sga_origin_layout` and verifies exact byte offsets & default object identity |
| `StorePlanCheck(cls, attr, via_object_setattr, slot, offset)` | Re-runs `_rt.plan_store_attr` / `plan_field_store` and verifies exact slot/offset match |
| `DeletePlanCheck(cls, attr, via_object_delattr, offset, valid_offset)` | Re-runs `plan_delete` / `plan_delete_via_object` and verifies exact offsets |
| `UnshadowedCheck(cls, attr, valid_offset)` | Verifies `_ht_cached_keys` exists, is unshadowed, and matches `valid_offset` |
| `NoDictCheck(cls, attr, dict_offset)` | Verifies `plan_method_behind_dict` matches exact `dict_offset` |
| `GetSetCheck(cls, attr)` | Verifies `_rt.plan_getset_attr` succeeds on target `cls` |
| `FuncCheck(func, expected_digest, defaults, kwdefaults, own, require_version)` | Verifies callee `code_digest`, exact `__defaults__`/`__kwdefaults__` identity, expected `vectorcall` pointer, and valid `func_version == code_version` |
| `GlobalValueCheck(g, b, name, expected)` | Verifies watched global still resolves to the exact expected `ObjRef` |
| `CellValueCheck(cell, expected)` | Verifies closure cell still holds the exact expected `ObjRef` |
| `CTargetCheck(callable_ref, flags, is_method, has_cls)` | Verifies `extract_c_target` matches baked `METH_*` calling convention flags & `cls` presence |
| `RecordCtorCheck(cls, kind, nfields, has_meta, has_cell, cell_is_setattr)` | Re-plans `RecordCtor` in Process 2 and verifies identical allocation kind, arity, metaclass & watcher cell shape |
| `ImmortalCheck(obj)` | Verifies target object is genuinely immortal in Process 2 whenever `legalize()` elided its refcounts |
| `ImmutableVectorcallCheck(callable_ref)` | Verifies `_rt.immutable_vectorcall(obj) != 0` |

### 4.3 Patch Slot Taxonomy (`artifact.py`, `loader.py`)

All 16 `PatchSlot` kinds resolved into `$__pt` at load time:

- **Runtime & Helpers:** `HelperSlot(name)` (C runtime & CPython `dlsym` helpers + 6 direct-entry/generator stubs), `LeafTableSlot(table, index)` (`helpers[table] + 8*index`), `RuntimeAddrSlot(kind, arg, tag_or)` (layout type pointers, `deopt_sentinel`, `stackref_none`, `abc_counter`, static small ints, `None`/`True`/`False`, both raw and `| 1` deferred-stackref tagged).
- **Live Objects & Metadata:** `ObjAddrSlot(ref, addend, tag_or)` (raw `id(obj)`, `| 1` stackref, or `+ struct_field_offset`), `FloatBitsSlot(bits)` (pinned `float` `ob_fval` pointer), `CodeStateSlot(code_ref)` (`_rt.code_state_addr`), `GetSetSlot(cls_ref, attr, which)` (C `getter`/`closure`), `CTargetSlot(callable_ref, is_method, which)` (`meth`/`self`/`cls`), `ImmutableVectorcallSlot(callable_ref)`.
- **32-Bit Dynamic Version Tags (`loaduw`):** `TypeVersionSlot(cls_ref)`, `KeysVersionSlot(cls_ref, attr)`, `FuncVersionSlot(func_ref)`.
- **Per-Materialization Runtime Buffers:** `SiteWordsSlot(idx, addend)`, `BodyCellSlot(idx, addend)` (`GlobalCacheCells`), `DepSetSlot(addend)` (fresh `DepSet` attached to live globals/types/functions), `RecordFieldSlot(record_idx, field)` (re-planned `RecordCtor` `stores`/`cell`/`tuple_cell`/`new_fn`/`new_code`/`version`/`meta_version`).

### 4.4 `RelocatingLowerer` & The Fail-Closed `/proc/self/maps` Constant Auditor

Rather than duplicating `paal/hir/lowering/mirlowering.py`, [`RelocatingLowerer`](file:///work/git/x/codecache/reloc.py#L1598) subclasses `Lowerer` directly:
- Captures `site_words(...)` allocations, `IntToFloat(ConstInt)` newly pinned floats, `DepSet` watched items, and `body_cells` in exact allocation order.
- Wraps each `_op(op)` call so 32-bit dynamic version immediates emitted by `GuardType`, `IsTypeVersion`, `GuardClassVersion`, `GuardUnshadowed`, `GuardFunction`, `StoreField`, and `CallRecord` are tagged with `RelocConst(value, slot, is_u32=True)` — a subclass of `MirConst` that flows transparently through unmodified `legalize()`.
- **Pre-`legalize` immortality filter:** Removes any value-reconstructed non-small `PrimitiveRef` from `ir.meta['immortal']` *before* `legalize()` runs so `legalize()` emits normal refcounting instead of eliding incref/decref on an object that will be heap-allocated (mortal) in Process 2.
- **Fail-Closed Constant Auditor:** After `$__pt` rewriting, inspects **every surviving `MirConst`** in the entire MIR function. If any constant (or `val & ~7`, stripping stackref tag bits) falls inside **any virtual address range in `/proc/self/maps`**, or if `abs(val) > 0x10000` and `val` is not in the exact allowlist of known process-independent bitmasks / layout offsets / user `ConstInt` immediates, `compile_relocatable()` raises `UncacheableError`. This guarantees that **future HIR passes or lowering rules added on `master` can never silently leak a stale Process-1 pointer into the disk cache** — they fail closed immediately until modeled!

---

## 5. Prior Art Comparison & CPython 3.14t Pitfalls Solved

### 5.1 Comparison with Prior Art

| System | Primary Mechanism | Key Idea Adopted in `x/codecache` | Key Divergence for CPython / `paal` |
| :--- | :--- | :--- | :--- |
| **Eclipse OpenJ9 SCC** | Shared Class Cache + explicit AOT validation records (`CLASS_CHAIN`, `ASSUMPTION`, etc.) | Explicit declarative `ValidationRecord` list checked before exposing code; fail-closed rejection on class-hierarchy or layout drift | Python has no static classloaders or immutable layouts; we validate live `_rt.plan_*` offsets, `tp_version_tag`, `dk_version`, `func_version`, and re-attach `DepSet` watchers |
| **HotSpot Project Leyden (`AOTCodeCache`)** | Relocatable AOT code + runtime stub caching + constant/metadata tables | Caching process-wide runtime entry stubs (`stubs_cache.py`, 351x) alongside per-method code + PIC constant-pool indirection (`$__pt`) | Python functions have per-call-site `(globals, builtins)` and synthetic `exec()` dicts; we key by content-addressed `code_digest` + `VariantSpec` |
| **HHVM Jumpstart** | Persists profiling profiles + warms translation cache across restarts | Symbolic profile persistence (`profiles.py`) + boot-time bulk preloading (`preload_modules`) to eliminate warmup tax | `paal` runs inside CPython 3.14t with dynamic `sys.modules` imports and zero-GIL threads, enabling safe parallel preload |
| **ShareJIT (ART, OOPSLA 2018)** | Cross-process JIT code sharing via relocatable PIC + patchable indirection tables | Single-shot PIC `.text` with per-process data indirection so machine code stays immutable and byte-identical across ASLR bases | Verified via our 2-process bit-identical `.text` test with 300 dummy heap types injected before import |

### 5.2 Seven Concrete CPython 3.14t & `paal` Pitfalls Solved

1. **CPython 3.14 `@dataclass` `_ht_cached_keys = NULL` at import time:**
   - *Discovery:* On full HIR-compiling-HIR boot preload, 226/553 cached functions were initially skipped because `plan_instance_attr(cls, attr)` returned `None` on uninstantiated `@dataclass` classes (`paal/hir/ir/ops.py`, `paal/qbe/types.py`, `paal/asm/symbols.py`). Why? CPython populates `_ht_cached_keys` during `type_new` by scanning `__init__`'s bytecode — but `@dataclass` attaches `__init__` via `exec()` *after* `type_new`, leaving `_ht_cached_keys = NULL` until the first instance is created!
   - *Fix:* Safe pure-C pre-seeding (`_try_preseed_dataclass_keys` in [`engine.py`](file:///work/git/x/codecache/engine.py#L583)) strictly for plain `type` heap classes inheriting directly from `object` with `__dataclass_fields__`, no `__slots__`, no `__del__`, and no data descriptors: allocates via `object.__new__(cls)` and sets declared fields via `object.__setattr__(inst, fname, None)` — **zero Python code executed**, populating `_ht_cached_keys` cleanly. Eliminated 100% of `@dataclass` boot skips (20/20 on `paal.{bytecode,mir,sites}`, halving `live-qbe` skips from 29 -> 15).
2. **Free-threaded CPython 3.14t parallel preloading (`workers=N`):**
   - Because CPython 3.14t has no GIL, `preload_modules(..., workers=4)` runs zlib decompression, `marshal` decoding, `validate_all()`, and `$__pt` patching concurrently across threads (with per-thread `_rt.set_thread_disabled(True/False)` preventing hook re-entrancy), scaling preload from **237.3 ms -> 91.3 ms (2.6x speedup, 0.302 ms/fn)** on 302 cached compiler functions.
3. **CPython 3.14t `co_consts` immortality across processes:**
   - CPython 3.14t marks every `code.co_consts` entry immortal, so `legalize()` elides refcounting on them (`ir.meta['immortal']`). Spliced callees' `co_consts` must therefore resolve to the *target process's* immortal `co_consts` entry (`TupleItemRef(InstanceSlotAttrRef(code_ref, 'co_consts'), idx)`), while any remaining value-reconstructed non-small `PrimitiveRef` is dropped from `ir.meta['immortal']` before `legalize()` so sound refcounting is emitted.
4. **Innermost `CalleeFrame` attribution & `GuardFieldIs` fusion:**
   - When `paal/hir` splices a callee, `op.state.instr` points to the *outer* `CALL`, while `op.state.callee` holds the innermost spliced `(func, instr)` (`_state_code_and_instr`). Furthermore, `passes/refcounts.py` fuses `LoadField + GuardIs + Close` into `GuardFieldIs` for `MethodType.__func__/__self__`, `CellType.ob_ref`, `typing._SpecialGenericAlias.__origin__`, `property.fget`, and general instance/slot fields. Unifying `LoadField` and `GuardFieldIs` validation fixed all spliced method/property/dataclass functions across `paal`.
5. **Flow-sensitive CFG type tracking with `_strip_dup` & correlated polymorphic `IsSame(phi, Const)` narrowing:**
   - Inside polymorphic method dispatch diamonds and spliced callees, `passes/guards.py` elides redundant `GuardType`s using `_strip_dup(v)` (stripping `Dup` wrappers so `GuardType(Dup(x), T)` proves `x` has type `T` for a later `Dup(x)`!) and because branching on `IsSame(phi, Const(Method))` proves which `IsTypeVersion` arm executed. `_compute_flow_types()` mirrors `guards.py`'s `_strip_dup` semantics across `GuardType`, `GuardUnshadowed`, `GuardIs`, `StoreField`, `IsTypeVersion`, `IsInstance`/`IsInstanceKnown`, `LoadLocal`/`StoreLocal`, and correlated `HirPhi` branches — eliminating all 26 `load_field_no_owner` refusals on HIR-compiling-HIR.
6. **Private/synthetic `__globals__` dicts (`@dataclass`, `namedtuple`, `exec()`, `omcore` codegen):**
   - Functions generated by `exec()` carry private globals dicts absent from `sys.modules`. Seeding `InstanceSlotAttrRef(fn_ref, '__globals__')` and `'__builtins__'` in Pass 1a before global lookup resolution made `@dataclass` methods and `exec()`'d codegen functions cleanly cacheable.
7. **Process-wide entry & generator stub caching (`stubs_cache.py`):**
   - On cold boot, `paal.hir.lowering.entries.stubs()` invokes QBE 6 times (216.4 ms). Persisting all 6 relocatable stubs into `<epoch>/stubs_<arch>.pcc` (`4.7 KB`, supporting `amd64` + `arm64`, with `disable_hook=True` and corrupt-file recovery) drops cold-boot stub creation to **0.62 ms (351x faster, zero QBE runs)**.
8. **Isolated relocatable QBE worker subprocesses (`worker.py`) + self-acceleration:**
   - Stock `HirEngine` parallelizes QBE across `compile_workers` subprocesses (`paal.mir.worker`), whereas in-process QBE compilation inside `CachingHirEngine` added +15–21% cold-miss training latency. [`x/codecache/worker.py`](file:///work/git/x/codecache/worker.py) mirrors `WorkerTextStage` completely inside `x/codecache/` (sending `paal.qbe.il.render(records)` over a binary pipe and returning bit-identical `(text_bytes, pt_offset, arm64_relocs)` for both `amd64` and `arm64`, with automatic in-process fallback on pipe/crash failure). This reduced `cached-train` `pass1` to parity with `stock-hir` (`3.66s` vs `3.54s` on `live-qbe`; `2.57s` vs `2.55s` on HIR-compiling-HIR), and when given `worker_preload_cache=True`, the worker subprocess itself preloads cached `paal.{qbe,asm}` on startup (`threshold=10**9`, zero background compiles) to compile cold misses **1.16x faster** than in-process!

---

## 6. Reproducible Benchmarks & Measurements

> **Important Build Note (per `paal/docs/68`):** All measurements below were collected on **`CPython 3.14.10t` (free-threaded, built with neither PGO nor LTO)** on Linux `x86_64`, capped to `<= 6` vcores. Because a non-PGO/LTO interpreter has a slower `ceval` loop than a release build, CPython speedup ratios (`vs_cpy`) flatter the JIT; pay primary attention to raw wall times and **cached vs. stock HIR** comparisons.

### 6.1 Exhaustive Offline Census Across All 7 `paal` Compiler Packages (`amd64`)

Command: `.venv/bin/python -m x.codecache.bench.bench_selfcompile offline --jobs 6`

| Package | Live Codes | HIR Compiled | Cached & Verified | % Cached | Stock `.text` (KB) | Reloc `.text` (KB) | Zlib Disk (KB) | Materialize (ms) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `paal.asm` | 960 | 959 | 959 | 100.0% | 3,932.8 | 3,728.7 | 2,399.1 | 165.1 |
| `paal.bytecode` | 51 | 51 | 51 | 100.0% | 311.9 | 296.9 | 176.1 | 10.5 |
| `paal.cpy` | 99 | 99 | 99 | 100.0% | 913.9 | 869.4 | 431.2 | 26.0 |
| `paal.hir` | 1,387 | 1,387 | 1,387 | 100.0% | 16,271.0 | 15,507.4 | 7,546.4 | 359.9 |
| `paal.mir` | 199 | 199 | 199 | 100.0% | 661.2 | 628.2 | 446.5 | 34.8 |
| `paal.qbe` | 1,109 | 1,108 | 1,108 | 100.0% | 11,800.1 | 11,168.5 | 5,700.5 | 308.8 |
| `paal.sites` | 30 | 30 | 30 | 100.0% | 466.7 | 442.8 | 221.1 | 10.9 |
| **TOTAL** | **3,835** | **3,833** | **3,833** | **100.0%** | **34,357.7** | **32,641.9 (-5.0%)** | **16,920.9** | **916.0** |

- **Refusals / Errors:** `UncacheableError = 0`, `LoadError = 0`, `CacheError = 0` (1 HIR refused, 1 HIR error out of 3,835).
- **Patch tables:** `960.7 KB` total (avg **32.1 slots/fn**).
- **Compile CPU time:** `1,021.27 s` stock vs. `1,157.21 s` reloc (**+13.3%**).
- **Materialize latency:** **916.0 ms** total (**0.239 ms/fn**, **1,115x faster** than compiling).

### 6.2 Cross-Arch `arm64` Multi-Package Verification

Compiled, encoded/decoded, and patched all functions in `paal.{bytecode,mir,sites}` across two 4KB-shifted 48-bit bases via `Arm64Linker`:
- **302 / 302 (100.0%)** compiled & patched (**0** refused, **0** errors) in 44.6 s.
- `.text` = `1,430.2 KB`, **53,436 relocations** (avg **176.9/fn**), **8,232 patch slots**, compressed disk = `1,064.0 KB`, patch time = **1.181 ms/fn**.

### 6.3 Live QBE Self-Compilation (`paal/qbe/tests/jitcases` -> `records_to_code`)

Each mode runs in a fresh OS process with independent ASLR; **100% of compiled jitcase `.text` SHA-256 hashes match bit-identically across all 5 processes**.

**A. Full 43/43 jitcases (189,867 IL lines)** — `.venv/bin/python -m x.codecache.bench.bench_selfcompile live-qbe --max-lines 0 --workers 4 --threshold 10 --steady-reps 1`

| Mode | `install` | `preload` | `pass1` | `cold_tot` | `steady` | `vs_cpy` | Compiles | Deopts |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cpython` | 0.0 ms | 0.0 ms | 13.11 s | 13.11 s | 13.14 s | 1.00x | 0 | 0 |
| `stock-hir` | 2.3 ms | 0.0 ms | 15.20 s | 15.20 s | 15.39 s | 0.85x | 1,044 | 129,192 |
| `cached-train` | 2.2 ms | 0.0 ms | 17.66 s | 17.66 s | 9.04 s | 1.45x | 1,148 | 151,030 |
| `cached-lazy` | 2.3 ms | 0.0 ms | 14.18 s | 14.18 s | 9.53 s | 1.38x | 638 | 84,159 |
| `cached-preload` | 2.1 ms | 470.1 ms | **10.54 s** | **11.01 s** | 10.21 s | 1.29x | 300 | 136,308 |

- **Cache stats:** Train saved **421/424 (99.3%)** (`unsymbolizable_object: 3`), `417` code files (`3,376.4 KB`) + `413` profiles (`214.0 KB`). Lazy reload: **417/417 (100.0%)** hits, **0** load failures (`554.2 ms`).
- **Cold-start speedups:** **1.38x** faster than cold `stock-hir` (`15.20s -> 11.01s`) and **1.19x** faster than `cpython` (`13.11s -> 11.01s`).
- **Post-upgrade 43/43 verification (`warm_dataclasses=True` + `workers=4` + `use_reloc_worker=True`):** Re-verified 43/43 bit-identical `.text` SHA-256 across all 5 processes with 0 cache errors, **417/417 (100.0%)** lazy hits (0 load failures), preload improved from `338 loaded / 30 skipped (470.1 ms)` to **`353 loaded / 15 skipped (359.5 ms)`**, and `cached-train` `pass1` closed from `+16.2%` to `+3.3%` vs. `stock-hir` (`15.45s` vs. `14.96s`).

**B. 36/36 jitcases (`<= 6000` lines, 49,860 IL lines) WITH 4-thread parallel preload + `warm_dataclasses=True` + `use_reloc_worker=True`** — `.venv/bin/python -m x.codecache.bench.bench_selfcompile live-qbe --max-lines 6000 --workers 4 --threshold 10 --steady-reps 2`

| Mode | `install` | `preload` | `pass1` | `cold_tot` | `steady` | `vs_cpy` | Compiles | Deopts |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cpython` | 0.0 ms | 0.0 ms | 3.02 s | 3.02 s | 2.91 s | 1.00x | 0 | 0 |
| `stock-hir` | 1.9 ms | 0.0 ms | 3.54 s | 3.54 s | 2.30 s | 1.26x | 1,043 | 51,104 |
| `cached-train` | 1.8 ms | 0.0 ms | **3.66 s** | **3.66 s** | 2.32 s | 1.25x | 1,138 | 34,094 |
| `cached-lazy` | 2.5 ms | 0.0 ms | 5.18 s | 5.18 s | 1.95 s | 1.49x | 623 | 63,756 |
| `cached-preload` | 2.1 ms | **354.8 ms** | **2.14 s** | **2.50 s** | **1.90 s** | **1.53x** | 286 | 65,371 |

- **Cold-start & steady speedups:** **1.42x** faster than cold `stock-hir` (`3.54s -> 2.50s`, **1.59x** in quiet single-rep run `3.57s -> 2.24s`), **1.21x** faster than `cpython` on cold boot (`3.02s -> 2.50s`), and **-17.5%** steady-state vs. `stock-hir` (`2.30s -> 1.90s`).
- **Training parity via `x/codecache/worker.py`:** Offloading relocatable QBE+ASM to isolated per-thread subprocesses brought `cached-train` `pass1` from `4.31s` (+21% over `stock-hir`) down to **`3.66s`** (+3.4% vs `stock-hir` `3.54s`), with **419 / 422 (99.3%)** cacheable (`3.39 MB` codes, `214 KB` profiles) and **0** cache errors.
- **Preload improvement:** `warm_dataclasses=True` + `workers=4` cut preload latency from `643.6 ms -> 354.8 ms` and eliminated 100% of `@dataclass` skips (loaded **350**, skipped only **15** from 3 non-dataclass `super().__init__` classes: `Amd64Assembler`, `_Amd64SysvAsmEmitfn`, `SectionSymbolDef`).

**C. Self-Accelerated `x/codecache/worker.py` Subprocess A/B (60 functions from `paal.{mir,cpy,bytecode}`):**

| Worker Mode | Functions Compiled | Worker Boot | Compile Time (60 fns) | ms / fn | Bit-Identical |
| :--- | ---: | ---: | ---: | ---: | :---: |
| `in_process` (`reloc_worker=None`) | 60 / 60 | 0.0 ms | 5.25 s | 87.50 ms | Yes |
| `worker_cold_cpython` (`preload_cache_dir=None`) | 60 / 60 | 576.6 ms | 4.80 s | 80.03 ms | Yes |
| `worker_self_accel` (`preload_cache_dir=<warm_qbe_cache>`) | 60 / 60 | 1,059.8 ms | **4.54 s** | **75.70 ms** | Yes |

*(End-to-end compile time includes unaccelerated parent-process HIR lifting/passes/lowering/legalize + worker-process QBE/ASM: self-accelerated worker is **1.16x** faster than in-process and **1.06x** faster than a cold CPython worker while producing 60/60 bit-identical `.text` binaries.)*

### 6.4 Free-Threaded Parallel Preload & `@dataclass` Pre-Seeding Scaling

Measured across 302 cached artifacts (`paal.{bytecode,mir,sites}`, `893.8 KB` on disk) in fresh processes:

| Configuration | Wall Time (ms) | Per-Function (ms/fn) | Loaded | Skipped | Speedup |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `workers=1, warm_dataclasses=False` | 237.3 ms | 0.842 ms | 282 / 302 | 20 | 1.00x |
| `workers=1, warm_dataclasses=True` | 156.1 ms | 0.517 ms | **302 / 302** | **0** | 1.52x |
| `workers=2, warm_dataclasses=True` | 118.4 ms | 0.392 ms | **302 / 302** | **0** | 2.00x |
| `workers=4, warm_dataclasses=True` | **91.3 ms** | **0.302 ms** | **302 / 302** | **0** | **2.60x** |

### 6.5 Full HIR-Compiling-HIR Self-Acceleration (All 6 Active Compiler Packages)

Command: `.venv/bin/python -m x.codecache.bench.bench_hir_selfcompile --limit 40 --workers 4 --threshold 20` (39/39 target compiles verified identical across all 5 processes, 0 cache errors, using `_strip_dup` flow tracking, `warm_dataclasses=True`, 4-thread parallel preload, and `use_reloc_worker=True`):

| Mode | `preload` | `pass1` | `cold_tot` | `steady` | `vs_cpy` | Compiles | From Disk |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cpython` | 0.0 ms | 2.01 s | 2.01 s | 1.95 s | 1.00x | 0 | 0 |
| `stock-hir` | 0.0 ms | 2.51 s | 2.52 s | 2.81 s | 0.70x | 1,500 | 0 |
| `cached-train` | 0.0 ms | 2.58 s | 2.58 s | **1.69 s** | **1.15x** | 1,931 | 1 |
| `cached-lazy` | 0.0 ms | 3.39 s | 3.39 s | 2.12 s | 0.92x | 1,261 | 627 |
| `cached-preload` | **350.7 ms** | **1.89 s** | **2.25 s** | 2.32 s | 0.84x | **825** | **642** |

- **Cache stats:** **601 / 605 (99.3%)** cacheable across all 6 active packages (`qbe: 200`, `hir: 192`, `cpy: 48`, `mir: 27`, `asm: 25`, `bytecode: 14`; only 4 `unsymbolizable_object`, **0 `load_field_no_owner`** down from 26 before `_strip_dup`!), `592` codes (`4.27 MB`) + `582` profiles (`277 KB`). Lazy hit rate: **630 / 632 (99.7%)**.
- **Boot preload impact:** `warm_dataclasses=True` + 4-thread parallel preload raised preloaded functions from `327 -> 503` (+54%), cut preload skips from `226 -> 36` (-84%), cut preload latency from `558.1 ms -> 350.7 ms` (`0.697 ms/fn`), cut background compiles nearly in half (`1,500 -> 825`), and achieved **1.12x** cold-start speedup vs. `stock-hir` (`2.52s -> 2.25s`) with `pass1` (`1.89s`) beating `cpython` (`2.01s`).
- **Training parity:** With `use_reloc_worker=True`, `cached-train` `pass1` matched `stock-hir` (`2.58s` vs `2.51s`, +2.8%) and reached `1.69s` steady-state (**1.15x faster than CPython**, **-39.9% vs. `stock-hir`**).

### 6.6 Real-World `omcore` Workloads

Command: `.venv/bin/python -m x.codecache.bench.bench_real_cache --workloads sql_render marshal json_stream http_ping --workers 4 --threshold 10 --settle-budget 35` (100% deterministic output match across all 5 processes per workload):

| Workload | Cacheable | Disk (KB) | Lazy Hits (Fail) | 1st-Window (`stock -> preload`) | Steady CPython | Steady `stock-hir` | Steady `cached-lazy` | Steady `cached-preload` |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sql_render` | 113 / 145 (77.9%) | 231.1 | 99 / 99 (0) | 627.7 -> 330.6 us (**1.90x**) | 488.4 us | 227.4 us | **131.7 us** (3.71x) | 243.5 us |
| `marshal` | 69 / 90 (76.7%) | 138.7 | 48 / 50 (2) | 177.0 -> 151.2 us (**1.17x**) | 168.0 us | 56.4 us | 55.8 us (3.01x) | **46.9 us** (-16.8%) |
| `json_stream` | 73 / 76 (96.1%) | 280.7 | 71 / 71 (0) | 5,905 -> 2,206 us (**2.68x**) | 3,728.3 us | 1,455.0 us | 1,414.0 us (2.64x) | **1,409.7 us** (-3.1%) |
| `http_ping` | 246 / 255 (96.5%) | 1,132.9 | 246 / 246 (0) | 560.5 -> 308.8 us (**1.82x**) | 458.4 us | 247.0 us | **236.5 us** (1.94x) | **238.0 us** (-3.7%) |

*(The ~22% uncacheable functions in `sql_render`/`marshal` are dynamically synthesized `<locals>` closures created inside `paal/tools/bench.py:_make` via `exec()` and `omcore`'s reflection factories. Re-verifying `json_stream` and `http_ping` after the `_strip_dup` flow-type fix eliminated all `load_field_no_owner` refusals, lifting cacheability to **75 / 76 (98.7%)** on `json_stream` [73/73 lazy hits, 0 failures, 2.60x 1st-window speedup] and **250 / 254 (98.4%)** on `http_ping` [250/250 lazy hits, 0 failures, 1.79x 1st-window speedup].)*

### 6.7 Python Stdlib (12 Subsystems) + Standalone `__main__` Script + `exec()`

Command: `.venv/bin/python -m x.codecache.bench.bench_stdlib --workers 4` (`json`, `re`, `difflib`, `urllib`, `email`, `csv`, `html`, `ast`, `tomllib`, `collections`, `dataclasses`, `argparse`):

- **Stdlib 12-subsystem suite:** **143 / 146 (97.9%)** cacheable (`681.2 KB` codes + `53.4 KB` profiles); **142 / 142 (100.0%)** lazy reload hits with **0** load failures; `preload_modules` loaded **131 / 131** with **0** skips (`180.0 ms`); steady-state `cached-lazy` **0.618 ms** vs. `stock-hir` **0.883 ms**.
- **Standalone user script (`__main__`) + `exec()`:** **6 / 6 (100.0%)** cacheable; both `__main__` functions and dynamically `exec()`'d code with private globals dict reloaded cleanly from disk across processes with exact result match.

---

## 7. Verification Matrix

All **24 automated tests** under [`x/codecache/tests/`](file:///work/git/x/codecache/tests) pass cleanly (plus `paal/hir/tests/test_independence.py` confirming zero impact on `paal/`):

- [`test_unit.py`](file:///work/git/x/codecache/tests/test_unit.py) (7 tests): epoch determinism & salting; type-sensitive `code_digest`; side-effect-free `ObjRef` round-trip (with exploding `__getattr__`/`__repr__` trap class); CRC32/truncation codec corruption; `DiskCacheStore` multi-variant & corrupt-file resilience; `prune_stale_epochs()` & `enforce_max_bytes()` LRU eviction; symbolic `ProfileStore` round-trip.
- [`test_soundness.py`](file:///work/git/x/codecache/tests/test_soundness.py) (6 tests): **2-process bit-identical `.text`** with 300 shifted dummy heap types; **post-reload live mutations** (global rebind, monkey-patched staticmethod, instance method shadowing, managed-dict overflow, spliced callee `__defaults__` mutation); **shifted `__slots__` & inline-dict layout rejection** (proving `FieldPlanCheck` rejects stale offsets); **500x refcount & block leak check**; **cross-arch `arm64`** compile & multi-base `Arm64Linker` patching; **8-process concurrent shared-cache stress**.
- [`test_hir_features.py`](file:///work/git/x/codecache/tests/test_hir_features.py) (4 parametrized modes: `call_stats`, `direct`, `hookless`, `preload`): 17 HIR workloads spanning arithmetic, big ints, virtual iterators, slots/properties/defaults, `DeleteField`, `NamedTuple`/dataclasses/custom metaclass, 3-way polymorphic dispatch, kwargs/varargs/C calls/`LoadGetSet`, `map(partial)`, `isinstance`/ABC tokens, `IntEnum`, mutable globals, closures, generators, spliced exceptions, watched deps, and bound method attributes.
- [`test_extended.py`](file:///work/git/x/codecache/tests/test_extended.py) (7 tests): `stubs_cache` live `amd64` + cross-arch `arm64`; corrupt `stubs_<arch>.pcc` recovery; standalone `__main__` + `exec()` synthetic globals; 8-subsystem stdlib cross-process preload; A/B verification of `warm_dataclasses=True` + 4-thread free-threaded parallel preload; **profile-guided fast recompile after `__slots__` layout shift** (verifying stale code is rejected fail-closed while persisted `ProfileStore` jumps straight to Tier-2 optimizing with 0 Tier-1 `entry` compiles); **`x.codecache.worker` bit-identity on `amd64` + `arm64`, crash recovery, and live `CachingHirEngine` integration**.
- **Static checks:** `ruff check x/codecache/` = **0 errors**, `flake8 x/codecache/` = **0 errors**, `mypy --explicit-package-bases --follow-imports=silent x/codecache/` = **0 errors** across all 25 source files.

---

## 8. Minimal Non-Contended Merge Surface into `paal/` Core

Everything above runs with **zero edits to `paal/`**, proving how cleanly persistence layers atop the existing HIR/MIR/ASM architecture. When ready to integrate into `master`, only **four small, low-contention hooks** would substantially improve production integration:

1. **Unified relocatable message in `paal/mir/textstage.py` (~25 lines):**
   - *Why:* Today [`x/codecache/worker.py`](file:///work/git/x/codecache/worker.py) provides isolated relocatable QBE workers without touching `paal/`, but that spawns a second worker pool alongside `paal.mir.worker` (which serves Tier-1 `ENTRY` compiles).
   - *Change:* Add a `('reloc', il, arch, fn_name, n_slots)` request/reply variant to `paal/mir/textstage.py:worker_main` returning `(text_bytes, pt_offset, arm64_relocs)` over the existing pipe, eliminating duplicate worker processes and optionally preloading cached `paal.{qbe,asm}` once per worker.
2. **Engine registration / CLI flag (`paal/engines.py` / `paal.install`, ~5–10 lines):**
   - Expose `engine='hir-cached'` (or a `codecache_dir` parameter on `paal.install()`) and call `ensure_cached_entry_stubs()` inside `HirEngine` startup so cached boots immediately get the 351x stub speedup.
3. **Cache-aware fast-lane trigger (`paal/hir/runtime/engine.py` or `_rt`, optional):**
   - For functions not preloaded up front (lazy mode), checking whether a `code_digest` exists on disk at `threshold=1` avoids paying `threshold` interpreted calls before loading an already-compiled artifact.
4. **`slots=True` on compiler IR `@dataclass`es (optional):**
   - Adding `slots=True` to high-frequency IR dataclasses in `paal/hir/ir` and `paal/qbe` removes the CPython 3.14 `_ht_cached_keys = NULL` boot-preload delay naturally while shrinking compiler heap footprint.

---

## 9. Honest Limitations & Future Work

1. **Ephemeral `<locals>` closures & per-run `exec()` classes:** Closures or dynamically synthesized classes created inside function bodies (`<locals>`) or ephemeral `exec()` calls (such as `paal/tools/bench.py:_make` wrappers) have no stable cross-process symbolic path and fail closed with `UncacheableError('unsymbolizable_object')`.
2. **Non-dataclass `super().__init__` subclasses at boot preload:** Pure-C pre-seeding safely handles `@dataclass`es without running Python, but normal classes using `super().__init__` (e.g., `Amd64Assembler`, `_Amd64SysvAsmEmitfn`) have `NULL` `_ht_cached_keys` until their first instantiation; they are safely skipped during `preload_modules` and load immediately on first lazy call.
3. **Training-time I/O on transient Tier-2 compiles:** Currently every non-held-back optimizing compile attempts persistence. Deferring disk writes until a function settles (survives N calls without storming/re-profiling) would cut training disk churn and avoid caching short-lived pre-polymorphic variants.
4. **Selective inline `imm32` patching for 32-bit version tags (optional):** The sole tight loop with >3% `$__pt` overhead (`loop_poly_dispatch`, +6.33% / +0.68 ns/iter) stems from `movl __pt+off(%rip), %r; cmpl %r, disp(%obj)` vs. `cmpl $imm32, disp(%obj)`. On workloads dominated by polymorphic type guards, selectively patching 32-bit version immediates inline would eliminate even that small gap.
5. **Live `arm64` hardware execution:** All 302 `paal.{bytecode,mir,sites}` functions and all 6 entry stubs were cross-compiled to `arm64` and patched across multiple 4KB-shifted 48-bit bases via `Arm64Linker` (both in-process and via `x/codecache/worker.py`, bit-identical), but live execution verification on physical `aarch64` hardware remains to be run once tested on an `arm64` host.
