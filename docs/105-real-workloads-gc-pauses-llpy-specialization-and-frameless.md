# 105 - Real-Workload Perf: Mimalloc GC Pause Fixes, Callsite-Specialized `llpy`, Frameless Widening, and Compiler Optimizations

## 1. Goal, Baseline, and Architectural Constraints

Following the introduction of the 18-workload `bench_real` suite (`docs/103`) and the `llpy` inline callsite exact-type specialization patch (`docs/104`), this 10-hour performance work chunk integrated `x/llpy_specialization.patch`, deeply profiled all 18 real-world workloads in `paal/tools/bench_real` (plus `gc.collect(0)` mimalloc segment retention via a custom C inspector), and executed 8 targeted, general optimization waves on PGO+LTO CPython 3.15.2t (Linux, AMD Threadripper 3960X, L3-CCX pinned).

All standing architectural constraints were strictly maintained across every commit:
- **Aggressively free-threaded only:** **zero** new `ST_HEAD_ADDR` single-threaded fast-path crutches. Every new lock-free or concurrent primitive uses CPython 3.15t's thread-ownership invariants (`ob_ref_local == 1 and ob_tid == tid and ob_ref_shared == 0 and ob_mutex == 0`), inline `mutex_trylock`/`mutex_unlock`, `PyCriticalSection`, or immutable-type lock-free reads.
- **No C++ runtime bloat:** `paal/_rt` was not modified; `_rt` `H(...)` helper count remains **29** (`<= 30`).
- **Cross-architecture & cross-OS parity:** all new `llpy` stubs and HIR ops compile and assemble cleanly for both `amd64` and `arm64` (`via_text=False` == `via_text=True`), and Linux/Darwin layouts remain heap-neutral.
- **Synced `vault` AOT cache:** every new HIR op, `llpy` stub, and constant/validation check (`LruCacheCheck`, `QualnameRef`, `FieldPlanCheck`, dynamic bound `PyMethodDef*`) is relocated and verified under cross-process reload with `from_cache=True` and `deopts=0`.
- **Clean boundaries:** zero `paal/hir` imports in `paal/rote`, lazy `vault`/`viz`, `slots=True` on all new dataclasses, and zero permanent allocations on `paal-scratch`.

---

## 2. Initial 18-Workload Profiling & Root-Cause Findings

Before optimizing, we collected an L3-pinned baseline (`79bbc10`, `0.5598x` / `1.786x` geomean across the 17 standard `bench_real` workloads; `0.5442x` / `1.838x` including `goyaml` with `compile_workers=4`), exact retired instruction footprints (`paal.tools.footprint`), weighted HIR generic/leaf/frameless blocker breakdowns, and mimalloc segment diagnostics. Eight concrete systemic bottlenecks stood out:

1. **Five scratch/clean mimalloc GC segment leaks (`jq` 60% time in `gc.collect(0)`, `4.4ms -> 33.5ms`):**
   Using a custom mimalloc segment inspector (`_mi_heap_area_visit_blocks`), we traced the 6x–12x `gc.collect(0)` regression under free-threaded CPython 3.15t to **five exact leaks** pinning sparse dead segments on `paal-scratch` and `paal-jit`:
   - `RecordedProfile.__init__` (`paal/hir/profiling/reading.py`) called `_rt.settle_noted_types()` on `paal-scratch`, allocating permanent `PyWeakref_NewRef` entries into scratch segments.
   - `ScratchRunner` (`paal/clean.py`) used `threading.Thread`, running 15 `threading.py` frames on `paal-scratch` before disabling hooks and re-enabling hooks before `Thread._delete()`.
   - `warm_compiler(direct_entries=True)` (`paal/hir/runtime/compiling.py`) and `stubs_cache.py` built the 6 direct-entry stubs via full QBE+ASM directly on the clean `paal-jit` thread (`+6–10ms` `gc0` fragmentation), and `_ensure_backend_loaded` did not warm `amd64_op()`.
   - `BuiltinRules.classes_asked_about` (`paal/hir/lifting/builtins.py`) built `tuple(e.value.obj for e in items)` on `paal-scratch` and pinned it into `md['pins']`, bypassing `clone_clean_metadata`'s `_OPAQUE_SEQ_KEYS` and permanently pinning `_Py_MIMALLOC_HEAP_GC` pages.
   - Accessing `code.co_varnames`/`co_cellvars`/`co_freevars` (and `_rt.get_code_info`) on `paal-scratch` lazily populated CPython's `PyCodeObject._co_cached` with untracked `tuple[str, ...]` objects directly on `paal-scratch`'s GC heap (80 leaked tuples pinning 32 GC pages = 18,580 empty slots on `jq` alone).

2. **Unspecialized `bytearray` and `str * int` (`qr` >35% time, `minitui`, `sql_render`):**
   `bytearray[i]`, `bytearray[i] = v`, `bytearray[a:b]`, `any`/`all` on `bytes`/`bytearray`, and `str * int` fell through to generic C calls (`Leaf BINARY_OP` / `Leaf STORE_SUBSCR`), blocking frameless compilation in `qr` (`is_encoding_region`, `Buffer.__getitem__`), `minitui` (`_display_char`), and `sql_render` (`PartRenderer._write`).

3. **Unfused tuple slicing & unpacking (`btreemap` >30%, `btreeseq`, `abnf`):**
   Immutable persistent-tree updates like `(*t[:i], v, *t[i+1:])` and `t[:i] + t[i+1:]` had no `TupleSlice` op (leaving 25,780 `Leaf BINARY_SLICE`/call in `btreemap`) and allocated temporary slice tuples, an intermediate `list`, and a final `tuple`.

4. **Narrow frameless eligibility (`cbor` 23.9% call/frame overhead, `dataclasses` 17.5%, `jmespath` 10.2%):**
   Functions with `co_kwonlyargcount > 0`, `CALL_BOUND` constructors, cold `co_exceptiontable` blocks, `StoreField(fresh=True)`, pure/bound C methods (`BytesIO.read`/`write`, `struct`, `re.Pattern.fullmatch`, `str.encode`, `list.append`), or `CallBuiltin(bool1/tuple1/list1/any/all)` were disqualified from frameless entries, and callers compiling before callees were never woken up when callees later became frameless.

5. **Callsite-specializable hot CPython internals (`minitui` `char_width` `@functools.cache`, `jq` 11.3% `(str, int)` dict lookups):**
   - `@functools.cache` (`_lru_cache_wrapper`) was not recognized by `is_definition()`, forcing generic calls on `char_width(ch)` across `minitui`.
   - `JqEvalContext.invoke` looked up `(name, arity)` in a `dict` inside a loop (`d.get((k0, k1), None)`), allocating a 2-tuple on every probe and calling generic `ll_dict_get_default` + `ll_is_pure_key_tuple`.

6. **Type-object polymorphism, `super()` properties, and lexicographic tuple ordering (`jmespath`, `dataclasses`):**
   - `cls._PAT.fullmatch(s)` (20,000/call in `jmespath`) saturated `Receivers` to megamorphic at 2 distinct class objects.
   - `LOAD_SUPER_ATTR` only handled method calls, missing `@property` reads like `super().cost` (`DiscountLine.cost`).
   - `TupleCompare` (`<`, `<=`, `>`, `>=` on tuples) was unspecialized, blocking `StockKey.__lt__` and virtual tuple comparison elision.

7. **`bisect`, `Cls.__new__(Cls)`, PEP 709 `LOAD_FAST_AND_CLEAR`, and `CallEx` `*args` (`minitui_pdcmark`, `jmespath`, `jq`):**
   - `bisect_right`/`bisect_left` on `tuple[int, ...]` and `list[int]` (`_source_offset` 8,062/call in `minitui_pdcmark`) ran via generic C calls.
   - `object.__new__(Cls)` / `Cls.__new__(Cls)` (`LineStart.clone` 9,653/call) did not lower to `AllocInstance`.
   - Python 3.15 inlined comprehensions emitted `Generic LOAD_FAST_AND_CLEAR` at top level.
   - `f(*args)` into `CO_VARARGS`-only functions (`_check_all_lowercase(*parts)` in `jmespath`) emitted `paal_rt_call_ex`.

8. **Dataclass `__eq__`, polymorphic `==`, `try/finally` `d[k]`, and cold branches inside loops (`minitui`, `jmespath`, `cbor`, `minitui_pdcmark`):**
   - `COMPARE_OP` had no dunder splicing (blocking `Pos.__eq__` into `Span.__eq__` and causing `ran_python` to clear types on subsequent attribute reads), `None == None` missed identity comparison (`type(None).__eq__ is not object.__eq__`), and `val == '' or val == [] or val == {}` (`PythonRuntime.is_false` in `jmespath`) allocated fresh `[]`/`{}` and called `PyObject_RichCompare`.
   - `DictItem` refused any `try/finally` block (`CborDecoder.decode` 7.8% of `cbor`), even when the handler only reraised.
   - `cold_branch_way` rejected pruning any cold `if`/`elif` arm inside a loop whose tail jumped back to its own already-opened enclosing loop header (`LineStart._scan_space_inner` 7,254/call in `minitui_pdcmark`).

---

## 3. Summary of Optimization Waves (Commits `79bbc10` .. `b3bfc47`)

| Wave | Commit | Highlights | Key Measured Wins |
|---|---|---|---|
| **Wave 0** | `79bbc10` | Integrated `x/llpy_specialization.patch` adapted to `paal/llpy/lib/` + `slots=True` (`docs/104`). | Foundation for callsite-specialized `@mir_inline` `llpy` helpers. |
| **Wave 1** | `a882cc4` | Eliminated all 5 scratch/clean mimalloc GC segment leaks: zero-`_co_cached` `paal/bytecode/codeattrs.py`, deferred `settle_noted_types`, raw `_thread.start_new_thread` + 3 C locks in `ScratchRunner`, scratch direct-entry/vault stub builds + clean layout warming, deferred `synth_tuples` for `isinstance`, hardened `test_clean.py`. | `jq` `gc.collect(0)`: **`33.54ms -> 14.96ms`** (-55.4%); `paal-jit` heap **94.4% dense**; `jq`: `11.28 -> 8.53ms` (-24.4%); `cbor`: `5.30 -> 3.19ms`. |
| **Wave 2** | `a9fa2a4` | Free-threaded `bytearray` (`ByteArrayItem`, `StoreByteArrayItem`, `ByteArraySlice`) via thread-unique fast path + `mutex_trylock` + `PyCriticalSection` fallback (zero `ST_HEAD_ADDR`), `StrRepeat` (`ll_str_repeat`), and `any`/`all` on `bytes`/`bytearray`. | **`qr`: `9.29 -> 5.84ms` (`0.477x`, -37.1%!)**; `minitui_pdcmark`: `32.45 -> 30.46ms`. |
| **Wave 3** | `2d1611c` | `TupleSlice`, `TupleConcat`, `ListToTuple`, and fused single-allocation `TupleSplice` (`_fuse_tuple_splices` in `EscapeAnalysis` fusing `(*t[:i], v, *t[i+1:])` and `a[:i] + b[j:k]` into one `PyTuple_New`) + `TupleSlice` virtual iterator elision. | **`btreemap`: `4.29 -> 3.25ms` (`0.404x`, -24.2%!)** (`BINARY_SLICE`: `25,780 -> 0`); `btreeseq`: `5.57 -> 5.33ms`. |
| **Wave 4** | `3ded3a4` | Widened frameless eligibility (`co_kwonlyargcount > 0`, `CALL_BOUND` frameless dispatch, cold `co_exceptiontable` with `FRAMELESS_THROW_LEAF`, `StoreField(fresh=True)`), expanded pure & dynamic-bound `CallC` (`PyMethodDef*` + vault reloc), `bool(re.Match\|None)` folding, `CallBuiltin` frameless, and bottom-up `fl_waiting` wakeup. | **`cbor`: `fl` `12.0% -> 26.0%`, `3.11ms`** (`0.584x`); `jmespath`: `21.36 -> 19.17ms`; `dataclasses`: `fl -> 26.1%`. |
| **Wave 5A** | `4007484` | Polymorphic class-identity `LOAD_ATTR` PIC (2–6 classes via `receiver_classes`), `LoadTypeName` (`type(x).__name__`/`__qualname__`), non-method `LOAD_SUPER_ATTR` `@property` splicing + class constants, `TupleCompare` (`lt`/`le`/`gt`/`ge`) + `EscapeAnalysis` pair and single-side `BuildTuple` elision. | **`jmespath`: `19.17 -> 17.81ms`**; **`dataclasses`: `fl` `26.1% -> 36.4%`, `3.52ms` (`0.498x`)**. |
| **Wave 5B** | `5768087` | **Callsite-specialized `llpy` push:** (1) `CallLruCache` (`lru_cache_layout()` pure-Python probe + `is_definition()` recognition + `@mir_inline lru_cache_hit_inline(..., exact={'key': key_cls})` with exact CPython lock order `wrapper -> cache` + `vault` `LruCacheCheck`/`QualnameRef`); (2) `DictLookupTuple2` zero-alloc callsite-specialized 2-tuple dict/frozendict lookup (`@mir_inline dict_lookup_tuple2_inline(..., exact={'dict_obj', 'k0', 'k1'})` + single-block & cross-block loop `EscapeAnalysis` rewrite); (3) widened cold `StrRepeat`. | **`minitui`: `11.12 -> 6.20ms` (`0.283x`, -44.2%! 3.53x speedup!)**; `dataclasses`: `3.52 -> 3.35ms` (`fl=50.0%`); `jq`: `8.53 -> 8.25ms`; `cbor`: `3.02ms`. |
| **Wave 6A** | `875ebb3` | `BisectInt` (`ll_bisect_int` lock-free on `tuple[int, ...]` and unique/trylock on `list[int]`, returning unboxed `Rep.INT`), `Cls.__new__(Cls)` -> `AllocInstance(Cls)`, top-level PEP 709 `LOAD_FAST_AND_CLEAR`, and `CallEx` `CO_VARARGS` splicing (`varargs_tuple` forwarding). | **`minitui_pdcmark`: `30.41 -> 29.24ms` (`0.359x`, `fl` `32.3% -> 36.1%`)** (`_source_offset` spliced & frameless, `LineStart.clone` frameless); `jmespath`: `top_gen={}`. |
| **Wave 6B** | `86c85cb` | `COMPARE_OP` dunder splicing (`__eq__`/`__ne__`/`__lt__`/`__le__`/`__gt__`/`__ge__` + `resuming.py` `COMPARE_OP` & `oparg & 16` bool coercion + `NoneType == NoneType`), pure non-clobbering `PolyEq` (`ll_poly_eq_{obj,str,none,empty_list,empty_dict}` + zero-alloc `x == []` / `x == {}` fusion + callsite-specializable `poly_eq_inline`), `DictItem`/`DictLookupTuple2` inside pure reraise-only `try/finally` handlers, and cold-branch pruning inside enclosing loops (`_loop_members` + already-opened header check). | **`cbor`: `2.96ms`** (broke 3ms!); **`dataclasses`: `3.28ms` (`0.467x`)**; **`minitui_pdcmark`: `LineStart._scan_space_inner` 100% frameless (`kb=18 -> 6`)**; **`minitui`: `ResolvedStyle.__eq__` frameless, `Pos.__eq__` spliced into `Span.__eq__`, `Generic COMPARE_OP` -70%**; **`jmespath`: `PythonRuntime.is_false` 100% frameless, zero `[]`/`{}` allocs**. |
| **Fix** | `b3bfc47` | Caught by full 4,369-test sweep: disallow `LoadField(cold_attr=...)` in `frameless.py` (prevented 60-deopt `@cached_property` storms on newly frameless callers and eliminated reload recompile drift in `vault/tests/test_soundness.py`); prioritize inline `Compare(identity_side)` ahead of `PolyEq`; update 5 outdated graph-shape/profiling tests. | Full 4,369-test suite, `--hookless`, `--hir-refs 8`, and 24-module `soak --direct-entries` 100% green. |

### Engineering Lesson from A/B Testing (Inline Code Size vs. Callsite Specialization)

During Wave 6A, we A/B-tested adding extra inline QSBR lock-free branches inside `dict_lookup_tuple2_inline` and `lru_cache_hit_inline`. Although it reduced out-of-line helper calls, it increased caller native code size and regressed `jq` (`8.29ms -> 8.58ms`) and `minitui` (`6.43ms -> 6.58ms`) via L1 i-cache pressure; reverting immediately restored both. Guided by that measurement, Wave 6B kept `PolyEq` callsites ultra-compact (~20 bytes calling shared `@mir_fn` `ll_poly_eq_{obj,str,none,empty_list,empty_dict}` stubs) while preserving `poly_eq_inline` for callsite specialization where profitable.

---

## 4. Final Benchmarks

### 4.1 All 18 `bench_real` Workloads (`79bbc10` Baseline vs. `b3bfc47` Final)

Measured on quiet AMD Threadripper 3960X (PGO+LTO CPython 3.15.2t, `hir direct`, L3-CCX pinned via `profile_real.py --jobs 4`, plus solo CCX-0 readings for the 3 memory-bandwidth-sensitive workloads `minitui`, `jq`, and `minitui_pdcmark`, and `compile_workers=4` for `goyaml`).

| Workload | Baseline ceval (ms) | Baseline HIR (ms) | Baseline (`hir/ceval`) | Final ceval (ms) | Final HIR (ms) | Final (`hir/ceval`) | HIR Wall-Time Delta | Final Frameless |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `http_sha1` | 125.52 | 113.34 | `0.903x` | 123.87 | 110.18 | `0.889x` | `-2.8%` | 29.6% |
| `qr` | 12.46 | 9.21 | `0.739x` | 12.32 | **5.94** | **`0.483x`** | **`-35.5%`** | 25.9% |
| `abnf` | 1.82 | 1.34 | `0.735x` | 1.78 | 1.30 | `0.733x` | `-2.7%` | 14.6% |
| `cbor` | 7.56 | 5.30 | `0.701x` | 5.32 | **2.98** | **`0.561x`** | **`-43.7%`** | 26.0% |
| `jq` (solo / `jobs=4`) | 16.29 | 11.28 | `0.692x` | 15.73 | **8.01** (9.58) | **`0.509x`** (`0.583x`) | **`-29.0%`** | 25.9% |
| `http_ping` | 9.54 | 5.98 | `0.626x` | 9.58 | 6.04 | `0.631x` | `+1.2%` | 33.3% |
| `docwrap` | 6.48 | 3.84 | `0.592x` | 6.48 | 3.83 | `0.591x` | `-0.2%` | 23.2% |
| `btreemap` | 7.90 | 4.29 | `0.543x` | 7.94 | **2.85** | **`0.359x`** | **`-33.5%`** | 38.8% |
| `json_stream` | 5.99 | 3.15 | `0.526x` | 5.89 | 3.04 | `0.516x` | `-3.6%` | 23.8% |
| `dataclasses` | 7.07 | 3.70 | `0.524x` | 7.21 | **3.36** | **`0.465x`** | **`-9.4%`** | 48.0% |
| `minitui` (solo / `jobs=4`) | 22.45 | 11.68 | `0.520x` | 21.62 | **5.79** (7.91) | **`0.268x`** (`0.358x`) | **`-50.4%`** | 48.7% |
| `btreeseq` | 10.64 | 5.44 | `0.511x` | 10.61 | 5.27 | `0.497x` | `-3.0%` | 21.3% |
| `jmespath` | 41.80 | 21.36 | `0.511x` | 25.93 | **18.44** | `0.711x` | **`-13.7%`** | 40.0% |
| `reflect` | 1.32 | 0.60 | `0.453x` | 1.31 | 0.59 | `0.452x` | `-1.1%` | 20.5% |
| `sql_render` | 5.07 | 2.08 | `0.409x` | 4.99 | 2.05 | `0.412x` | `-1.0%` | 31.4% |
| `marshal` | 4.62 | 1.83 | `0.397x` | 4.75 | 1.81 | `0.382x` | `-1.1%` | 42.2% |
| `minitui_pdcmark` (solo / `jobs=4`) | 80.39 | 31.63 | `0.393x` | 79.09 | **29.29** (30.86) | **`0.370x`** (`0.380x`) | **`-7.4%`** | 37.0% |
| `goyaml` (`compile_workers=4`) | 30.53 | 10.27 | `0.336x` | 30.76 | **9.96** | **`0.324x`** | **`-3.0%`** | N/A |

- **17-workload geomean (excl. `goyaml`):** `0.5598x` (`1.786x`) → **`0.4983x` (`2.007x` speedup)** (all-`jobs=4`: `0.5118x` / `1.954x`).
- **18-workload geomean (incl. `goyaml`):** `0.5442x` (`1.838x`) → **`0.4866x` (`2.055x` speedup)** (all-`jobs=4`: `0.4989x` / `2.004x`).
- **18-workload HIR-vs-HIR geomean speedup:** **`1.179x` (`-15.2%` average HIR wall-time reduction)**.
- **Note on `jmespath` & `cbor` ceval variance:** `jmespath` (`41.80 -> 25.93ms`) and `cbor` (`7.56 -> 5.32ms`) had higher ceval baselines in the initial multi-worker capture; HIR wall-time comparisons (`21.36 -> 18.44ms`, `-13.7%`, and `5.30 -> 2.98ms`, `-43.7%`) reflect the true end-to-end speedup.

### 4.2 Classic Benchmark Suites (`taskset -c 0-2 python -m paal.tools.bench`, `b3bfc47`)

| Suite | Workload | ceval (ns) | HIR (ns) | Ratio (`hir/ceval`) | Speedup |
|---|---|---:|---:|---:|---:|
| `glue` | `attr_sum` | 4,906 | 1,330 | `0.27x` | 3.7x |
| `glue` | `method_sum` | 8,260 | 1,684 | `0.20x` | 4.9x |
| `glue` | `filter_map` | 9,700 | 2,115 | `0.22x` | 4.6x |
| `glue` | `slots_dot` | 13,295 | 2,362 | `0.18x` | 5.6x |
| `glue` | `bimorphic` | 13,518 | 1,337 | `0.10x` | 10.1x |
| `glue` | `dict_get` | 8,460 | 2,425 | `0.29x` | 3.5x |
| `glue` | `call_chain` | 19,332 | 316 | `0.02x` | 61.2x |
| `glue2` | `make_objects` | 26,964 | 11,470 | `0.43x` | 2.4x |
| `glue2` | `kw_calls` | 11,134 | 319 | `0.03x` | 34.9x |
| `glue2` | `fstrings` | 31,354 | 7,772 | `0.25x` | 4.0x |
| `glue2` | `dict_items` | 4,865 | 2,884 | `0.59x` | 1.7x |
| `glue2` | `type_checks` | 11,920 | 1,319 | `0.11x` | 9.0x |
| `glue2` | `abc_checks` | 143,945 | 5,767 | `0.04x` | 25.0x |
| `glue2` | `gen_pipeline` | 22,655 | 16,919 | `0.75x` | 1.3x |
| `glue2` | `await_chain` | 137,021 | 100,961 | `0.74x` | 1.4x |
| `glue2` | `try_except` | 23,295 | 5,214 | `0.22x` | 4.5x |
| `glue2` | `str_methods` | 20,407 | 14,653 | `0.72x` | 1.4x |
| `glue2` | `attr_update` | 6,996 | 2,440 | `0.35x` | 2.9x |
| `game` | `nbody` | 3,059,320 | 438,783 | `0.14x` | 7.0x |
| `game` | `fannkuch` | 6,262,741 | 1,060,524 | `0.17x` | 5.9x |
| `game` | `spectral_norm` | 4,346,664 | 143,416 | `0.03x` | 30.3x |
| `game` | `binary_trees` | 2,022,378 | 614,228 | `0.30x` | 3.3x |
| `game` | `fasta` | 942,704 | 519,893 | `0.55x` | 1.8x |
| `game` | `mandelbrot` | 2,597,668 | 101,220 | `0.04x` | 25.7x |
| `game` | `ray_dc` | 2,003,339 | 342,058 | `0.17x` | 5.9x |
| `game` | `ray_nt` | 2,111,753 | 328,397 | `0.16x` | 6.4x |
| `game` | `records` | 842,519 | 181,035 | `0.21x` | 4.7x |
| `game` | `scheduler` | 717,161 | 334,658 | `0.47x` | 2.1x |
| `numeric` | `int_loop` | 147,355 | 3,567 | `0.02x` | 41.3x |
| `numeric` | `float_loop` | 111,051 | 3,701 | `0.03x` | 30.0x |
| `numeric` | `poly_chain` | 158,514 | 5,196 | `0.03x` | 30.5x |
| `numeric` | `float_accum` | 99,990 | 2,783 | `0.03x` | 35.9x |
| `numeric` | `nested_loop` | 166,480 | 5,203 | `0.03x` | 32.0x |
| `numeric` | `counter_loop` | 99,379 | 2,386 | `0.02x` | 41.7x |
| `numeric` | `method_loop` | 128,423 | 2,017 | `0.02x` | 63.7x |

---

## 5. Verification Summary

- **`make check` (`flake8`, `ruff`, `mypy`):** 0 errors across all 692 source files.
- **Full repository test suite (`pytest -n auto paal`, 4,369 tests):** 100% passing (after fixing `LoadField(cold_attr)` frameless guard, `Compare(identity_side)` priority, and updating 5 outdated graph-shape/profiling tests).
- **`--hir-refs 8` refcount stress (`test_escape`, `test_direct_entries`, `test_m12`, `test_m13`, `test_containers_and_guards`):** 75/75 passed (0 refcount leaks, including 4-thread concurrent `bytearray`, `CallLruCache`, and `BisectInt` stress).
- **`--hookless` suite (`paal/tests`, `paal/hir/vault/tests`, `paal/rote/tests`):** 651/651 passed.
- **Cross-architecture `llpy` & HIR tests (`test_llpy`, `test_cross_arch`):** 100% passing on both `amd64` and `arm64`, including MIR block-count reduction checks for `dict_lookup_tuple2_inline`, `lru_cache_hit_inline`, and `poly_eq_inline`.
- **Cross-process `vault` reload (`vault/test_modern`, `vault/test_soundness`):** `from_cache=True`, `deopts=0`, and zero steady-state refcount/block drift across 500 full workload runs.
- **Zero-leak scratch-thread regression (`paal/tests/test_clean.py`):** 0 leaked GC-heap objects (tracked or untracked), 0 cross-thread freelist contaminations, and clean `paal-scratch` idle retirement in both `hir` and `vault` modes.
- **CPython stdlib differential soak (`python -m paal.tools.soak --direct-entries`):** 24/24 modules, **0 differing** (2 pre-existing known).
- **Architectural audits:** `paal/_rt` `H(...)` helpers = **29** (`<= 30`); new `ST_HEAD_ADDR` usages = **0**; `paal/hir` imports in `paal/rote` = **0**.

---

## 6. Remaining High-ROI Opportunities for Next Performance Chunk

1. **Generator / `<genexpr>` frame & `yield from` overhead (`jq` 25% in `_paal_yf_step_deep` / `_Py_MakeCoro` / `gen_dealloc`, `minitui` `cells_from_text` + 7 hot `<genexpr>`s, `jmespath` `_SepStringCasing.join.<locals>.<genexpr>` 17,128/call):**
   Eliminating or fusing single-use `any(<genexpr>)`/`all(<genexpr>)`/`''.join(<genexpr>)`/`tuple(<genexpr>)` loops and fast-pathing generator allocation/teardown is the single largest remaining lever across `jq`, `minitui`, `minitui_pdcmark`, and `jmespath`.
2. **Inlined `set` literal / 1-element `set` unpacking (`jmespath` `split_string_casing` 5.4%):**
   `s = {x}` / `[v] = s` still emits `Generic BUILD_SET 0` + `Leaf SET_ADD` + `Generic UNPACK_SEQUENCE 1`.
3. **Call trampoline specialization (`cbor` 19.2% in `entry:bound`/`entry:found`/`entry:known`, `abnf` 6.5%):**
   Direct-entry specialization for polymorphic/bound dynamic call targets and lightweight closure creation (`PyFunction_NewWithQualName` + `func_dealloc`, 2.5% of `abnf`).
4. **Remaining `jq` `gc.collect(0)` overhead (`15–19ms` vs `6.75ms` plain):**
   Investigate long-lived JIT metadata objects kept on the main/clean heap (e.g. `CodeMap` / compiled metadata / `pins`) that are still scanned during generation-0 GC collections; moving immutable compile metadata to GC-untracked / permanent-generation structures could reclaim another ~25–30% on GC-heavy workloads like `jq`.
