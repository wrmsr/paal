# 90 - Lock-free probes, direct call/dispatch entries, special/dunder splicing, and lock-free fresh stores

2026-11-24, following docs/89 (`ba94c8e`): a third autonomous performance pursuit (~10 hours) on `paal/hir` targeting
real Java-y, gluey Python workloads (`http_ping`, `marshal`, `json_stream`, `sql_render`), largely via deeper inlining
and eliminating call/dispatch/attribute/store/probe overhead while preserving exact Python frame semantics (tracebacks,
`sys._getframe()`, `f_locals`, exception handlers, signals, refcounts, GC/destructor timing), keeping `paal/hir`
decoupled from `paal/baseline`, and maintaining unconditional first-class amd64 and arm64 support (verified on real
QEMU `aarch64` plus Darwin `-U__linux__` and `x18` audits).

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; up to 44 used for parallel test/soak runs).
Host interpreter: **CPython 3.14.10t** (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0
**PGO+LTO**) at `/om/.pyenv/versions/3.14.10t-pgo-lto`. Cross-compiled **aarch64 CPython 3.14.10t** and `paal._rt` at
`/tmp/paal-a64` run under `qemu-aarch64`. All idle-machine `hirvary`, `hirbench`, `hirfoot`, and `hirleaves` numbers
below were measured on `0530450` (M13) vs the clean `base` snapshot `ba94c8e`; the final commit `77eb050` adds only two
tiny cold-path/compile-time soak correctness fixes (`ABCMeta` `issubclass(A, A)` and lexically nested `Callees`
filtering) that do not alter any hot benchmark path.

## The short version

1. **M8 (`bd60803`): hot deopt elimination, ABC submetaclasses, pure ops, `KeyError` landing elision, nested ctors.**
   Extended ABC shortcut caching to submetaclasses, lowered pure C dict/contains/`list.append`/`id` ops, added
   `KeyError` landing-pad elision on `DictItem` (`paal_dict_get_status`), enabled managed-dict builtin subclass method
   caching, and unlocked nested heap-class constructor splicing.
2. **M9 (`aeb91bd`): compile-time call binding, `kwonly` direct entries, bound-method `CALL_FOUND`, fast `CallEx`.**
   Added `direct_args` (`co_argcount + co_kwonlyargcount`) to `PaalCodeState` for `kwonly` direct entries, bound-method
   unwrapping and trailing-default filling in `CALL_FOUND`, `CallBound` + `CALL_BOUND` direct entry stub, fast
   `paal_rt_call_ex`, `memoryview` in `paal_fast_len`, and `tlbc_index == 0` fast path.
3. **M10 (`77404d6`): lean `CALL_BOUND`, profiled callback/bound splicing, `ResolveMethod` `getattr` fusion.**
   Moved `CALL_BOUND` and `CallEx(virtual=True)` argument buffers to borrowed C-stack scratch (owning them once inside
   the shared stub), added 2-word `Callees` profiling (`Callee.func`) + `_splice_profiled_call` for dynamic callbacks
   and cached bound methods (`omcore.dispatch`), added constant-owner field specialization, fused
   `getattr(obj, name)(...)` via `ResolveMethod` + `VirtualBoundMethod`, and widened/deepened inlining caps.
4. **M11 (`83013d4`): lock-free pure probes, cold `IsInstanceKnown`, property setters, bytes/enum/issubclass.**
   Replaced dict/MRO mutexes on hot pure reads with lock-free `paal_dict_probe_pure` (zero atomics for thread-owned
   dicts, QSBR lock-free for shared dicts) and O(1) lock-free `paal_resolve_method`. Fixed cold-cache deopts in
   `paal_isinstance_remembered`, added property setter splicing, pure `WeakrefNew`, `@classmethod` on instances,
   mutable class-value specialization, unboxed `BytesItem`, and pure `Enum` `==`/`in` & `issubclass`.
5. **M12 (`31a8095`): unprofiled-callee holdback, `LOAD_SPECIAL`, `__getitem__`/`enum.property` splicing, `CALL_VEC`.**
   Rejected splicing unprofiled (`profile is None`) callees that leave speculative `Leave`s while incrementing
   `held_back` so callers re-tier once callees profile (eliminating 572k-deopt storms in `json_stream`). Added
   `CallKnown` on despecialized `Const` call sites, `LOAD_SPECIAL` (`__enter__`/`__exit__`/`__aenter__`/`__aexit__`)
   lifting with polymorphic PICs and context-manager splicing, custom `__getitem__` & `EnumType.__getitem__` splicing
   (with pre-`done` `PyObject_GetItem` fallback), `enum.property` getter splicing, top-level `BuildEmptyDict`
   (`BUILD_MAP 0`), `object.__delattr__` -> `DeleteField`, and the shared `CALL_VEC` direct entry stub for
   `CallEx(virtual=True)`.
6. **M13 (`0530450`): top-level `StoreField(keeps=True)`, lock-free fresh `AllocInstance` stores, fast `CO_VARARGS`,
   `LoadGetSet`.** Promoted `StoreField(keeps=True)` + `Release` to top-level `STORE_ATTR` and `object.__setattr__`
   (eliminating `call_out()`, `ran_python()`, `GuardNoFrameObject`, and C `Py_XDECREF` on normal stores). Added
   lock-free `StoreField(fresh=True)` (`paal_store_attr_values_fresh`) via `EliminateGuards._mark_fresh_stores` for
   freshly allocated unescaped `AllocInstance` inline-values fields (zero mutex/atomics, zero `Py_INCREF` for immortal
   constants, dead `Release(Null)` pruned). Added fast `CO_VARARGS` (`*args`, `kwonly == 0`, no `**kwargs`) direct
   entry in `paal_rt_call_py`, `paal_rt_call_vec`, and `paal_rt_call_ex`, plus pure `LoadGetSet` for
   `re.Match.lastindex` and `re.Match.lastgroup`.
7. **Soak correctness fixes (`77eb050`): `ABCMeta` `issubclass(A, A)` & lexically nested `Callees` filtering.**
   Full 110-module CPython stdlib soaks caught two subtle edge cases (fixed and regression-tested):
   - `paal_issubclass_remembered` had a `derived == item` shortcut inside the `paal_abc_is(item)` branch; Python's
     `ABCMeta.__subclasscheck__` runs `__subclasshook__` *before* checking `subclass is cls`, so an ABC whose
     `__subclasshook__` rejects itself (`test_abc.test_subclasshook`) must return `False` for `issubclass(A, A)`.
   - `Callees.record` noted lexically nested functions created afresh by `MAKE_FUNCTION` inside the caller in
     `paal_noted_types`, retaining closure-captured locals until the compile thread polled `paal_noted_types_settle`
     (`test_scope.testLeaks`). Exposing `Emitter.code` and marking word 1 `SEVERAL` when `callee->func_code` is in
     `e.code.co_consts` (plus checking `self._code.co_consts` in `_splice_profiled_call`) fixes the retention while
     keeping persistent closure profiling and splicing (`omcore.dispatch` wrappers) intact.

## 1. Idle PGO+LTO benchmark results (`ba94c8e` -> `0530450`)

### A/B wall-clock comparison (`x/hirvary.py`, `--jobs 6 --repeat 6`, idle machine, PGO+LTO CPython 3.14.10t)

| workload | `base` (`ba94c8e`) median (least) | `m11` (`83013d4`) median (least) | `m12` (`31a8095`) median (least) | **`m13` (`0530450`) median (least)** | **`m13 / base`** |
|---|---:|---:|---:|---:|---:|
| `http_ping` | 6.703 ms (6.504) | 5.990 ms (5.869) | 5.775 ms (5.734) | **5.840 ms (5.698)** | **0.871x (-12.9%)** |
| `marshal` | 2.953 ms (2.908) | 2.761 ms (2.742) | 2.667 ms (2.584) | **2.703 ms (2.660)** | **0.915x (-8.5%)** |
| `json_stream` | 4.030 ms (4.023) | 3.857 ms (3.830) | 3.814 ms (3.762) | **3.800 ms (3.790)** | **0.943x (-5.7%)** |
| `sql_render` | 3.108 ms (3.067) | 2.698 ms (2.643) | 2.700 ms (2.556) | **2.640 ms (2.564)** | **0.849x (-15.1%)** |

Raw `m13` samples (ms/call):
- `http_ping`: `5.698 5.785 5.815 5.865 6.034 6.205`
- `marshal`: `2.660 2.668 2.701 2.706 2.739 2.765`
- `json_stream`: `3.790 3.793 3.796 3.805 3.830 3.892`
- `sql_render`: `2.564 2.616 2.624 2.657 2.717 2.766`

### Full comparison vs PGO+LTO CPython 3.14.10t ceval (`x/hirbench.py real`, idle machine, `0530450`)

| workload | ceval ns | opto ns | hir ns | **hir direct ns** | hir no hook ns | opto/ceval | **hir direct/ceval** | hir no hook/ceval | **hir direct / opto** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `http_ping` | 9,236,126 | 7,624,163 | 5,605,734 | **5,538,098** | 6,035,898 | 0.83x | **0.60x (1.67x)** | 0.65x | **0.73x (-27.4%)** |
| `marshal` | 4,843,251 | 3,371,097 | 2,476,556 | **2,467,291** | 2,550,048 | 0.70x | **0.51x (1.96x)** | 0.53x | **0.73x (-26.8%)** |
| `json_stream` | 6,223,130 | 4,923,354 | 3,741,938 | **3,641,011** | 3,890,523 | 0.79x | **0.59x (1.71x)** | 0.63x | **0.74x (-26.0%)** |
| `sql_render` | 5,132,292 | 4,019,760 | 2,618,475 | **2,679,669** | 2,791,193 | 0.78x | **0.52x (1.91x)** | 0.54x | **0.67x (-33.3%)** |

`hir direct` runs **1.67x-1.96x faster than PGO+LTO CPython 3.14.10t ceval** and **26-33% faster than built-in `opto`**
across all four real workloads (total machine code footprint 7,481 KB across all four workloads; only
`{'unsupported_op': 2}` refused, zero `internal_error`).

### Single-request instruction & I-cache footprint (`x/hirfoot.py` & `x/hirleaves.py`, `ba94c8e` -> `0530450`)

| workload | `base` (`ba94c8e`) instrs (lines, funcs) | **`final` (`0530450`) instrs (lines, funcs)** | total delta | `paal _rt` instrs | settled leaves/req |
|---|---:|---:|---:|---:|---:|
| `http_ping` | 848,590 (10,805, 184) | **721,376** (**10,737**, **157**) | **-127,214 (-15.0%)** | **84,335 (-39.1% vs 138,462)** | **0.0** (235 funcs) |
| `marshal` | 454,957 (2,747, 50) | **415,653** (**2,595**, **43**) | **-39,304 (-8.6%)** | **52,526** | **0.0** (63 funcs) |
| `json_stream` | 12,443,598 (4,934, 57) | **11,274,227** (**4,862**, **49**) | **-1,169,371 (-9.4%)** | **1,519,047** | **0.0** (73 funcs) |
| `sql_render` | 1,288,678 (4,605, 94) | **1,045,842** (5,396, **84**) | **-242,836 (-18.8%)** | **263,325** | **0.0** (108 funcs) |

Across all four real programs, settled deopts dropped to **0.0 leaves/req**, entered functions dropped by 10-15%
(e.g. `http_ping` 184 -> 157, `sql_render` 94 -> 84, `json_stream` 57 -> 49, `marshal` 50 -> 43), and total executed
instructions fell by **8.6% to 18.8%**.

## 2. Highlights & soundness lessons

1. **Unprofiled-callee holdback (`31a8095`).** When a caller compiled before a small callee had finished profiling,
   splicing the unprofiled callee emitted cold speculative `Leave`s inside the caller that never got specialized,
   causing 572k-deopt storms in `json_stream` (`JsonValueBuilder.__call__`, `StreamJsonRenderer._render_value`).
   Rejecting unprofiled callees that still have speculative `Leave`s while incrementing `graph.held_back` lets the
   caller re-tier cleanly once the callee's profile lands, cutting settled leaves to 0.0 across all four benchmarks.
2. **Lock-free pure dict/MRO reads on free-threaded 3.14t (`83013d4`).** Under `--disable-gil`, taking `ob_mutex` /
   critical sections on every `DictItem`/`DictGet`/`ResolveMethod` dominated `paal _rt` cycles. Reading thread-owned
   dicts directly with zero atomics and shared dicts via CPython 3.14t's QSBR lock-free path (`paal_dict_probe_pure`
   and O(1) `paal_resolve_method`) slashed `paal _rt` instructions by 39% on `http_ping`.
3. **Lock-free fresh stores & `_resumed_home` initialization (`0530450`).** Promoting `StoreField` inside unescaped
   `AllocInstance` constructors to `fresh=True` (`paal_store_attr_values_fresh`) removes mutexes, atomics, immortal
   `Py_INCREF`s, and dead `Release(Null)` ops. When every `StoreField` in a spliced constructor became non-leaving,
   `self._resumed_home` was never written before the unreachable `Resumed` load; zero-initializing `_resumed_home` at
   allocation keeps `pyqbe` SSA verification clean.
4. **Precision in `Callees` closure filtering (`77eb050`).** A naive `f->func_closure == nullptr` skip in
   `paal_profile_callee` fixed `test_scope.testLeaks` but broke persistent closure splicing (`omcore.dispatch`
   `wrapped` and `test_m10`). Distinguishing functions lexically nested in the caller (`e.code.co_consts`) from
   persistent external closures preserves full 3-level dispatch splicing while never noting or pinning ephemeral
   per-call closures.

## 3. Validation (final commit `77eb050`)

All checks were run against isolated snapshots/worktrees of the final commit `77eb050`:

| suite / check | platform / interpreter | result |
|---|---|---|
| `paal/hir/tests` (real QEMU `aarch64`, `/tmp/paal-a64`) | aarch64 Linux CPython 3.14.10t | **496 passed, 1 skipped** (0 failed) |
| `pytest paal` (full repo: HIR, baseline, pyqbe, pyasm, mir) | x86_64 Linux PGO+LTO 3.14.10t | **3,732 passed, 169 skipped, 8 xfailed** |
| `pytest paal/hir/tests --hir-refs 8` | x86_64 Linux PGO+LTO 3.14.10t | **497 passed** (0 failed) |
| `pytest paal/tests --engine hir` | x86_64 Linux PGO+LTO 3.14.10t | **400 passed, 261 skipped** (0 failed) |
| `pytest paal/tests --engine hir --hookless` | x86_64 Linux PGO+LTO 3.14.10t | **389 passed, 272 skipped** (0 failed) |
| `soak --engine hir --full` (110 CPython stdlib modules) | x86_64 Linux PGO+LTO 3.14.10t | **110 modules, 0 differing** (3 known) |
| `soak --engine hir --hookless --full` (110 modules) | x86_64 Linux PGO+LTO 3.14.10t | **109/110 matched** (1 known); 1 transient\* |
| `soak --full` (110 modules, built-in engine) | x86_64 Linux PGO+LTO 3.14.10t | **110 modules, 0 differing** (3 known) |
| `paal/hir/tests/test_independence.py` & `test_cross_arch.py` | amd64 + arm64 assembly | **7 passed** (0 failed) |
| `make check` (`flake8`, `ruff`, `mypy`) | 633 source files | **0 issues** |
| C++ `-U__linux__` syntax check (`helpers.cc`, `rt.cc`) | `g++` & `clang++` (`-std=c++20`) | **0 warnings, 0 errors** |
| `arm64` stubs & `x18` audit (all 6 stubs) | `arm64/linux` & `arm64/darwin` | **all 6 assembled, 0 `x18`/`w18` refs** |

\* In `soak --engine hir --hookless --full`, `test.test_decimal` once exited with SIGSEGV at `paal_make_list_steal`
(`paal/_rt/helpers.cc:1312`, dereferencing a null `PyStackRef`) during `bdb.Bdb.reset -> linecache.checkcache()`;
re-running `test.test_decimal` under `--engine hir --hookless` passed **17/17 consecutive runs** (including 4/4 exact
`--full --compile-workers 0` runs, 6/6 `--threshold 1 --compile-workers 0`, and 7/7 `--compile-workers 4`). Worth
keeping an eye on if a deterministic reproducer surfaces under hookless `pdb`/`linecache`.
