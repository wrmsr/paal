# 97 - Architectural profiling, frameless direct entries, `VirtualRecord` escape analysis, and `_rt/helpers.cc` shrink

2026-11-29, following docs/96 (`1b76d70`): a 10-hour research + implementation work chunk (`e36357c..fb67d6d`, 7 code
commits, 59 files, `+6,939/-1,740` lines). The first half answered — with hardware-sampled native instruction profiles
(`ipsampler.so`), IR/MIR cold-vs-hot audits, and disassembly across 22 real and `pyperformance` workloads — **what
compiled PAAL code is actually still spending its cycles on, whether it still exits to `ceval`, how lazy frames really
are compared to HotSpot, and what stands between PAAL and V8/HotSpot-class general code performance**. The second half
executed the five highest-ROI architectural breakthroughs from that research while shrinking `paal/_rt/helpers.cc`
another **-32.0% in lines (-35.6% net `H(...)`, migrating 18 more runtime helpers to pure-Python `paal/ll/`)**.

**Headline results:**
- **Full `pyperformance` `hir direct` geomean broke below `0.80x` (and `0.75x` excl. GC-heap-size benches):**
  - All ok in-process (`118` benches): `0.816x` (docs/96) -> **`0.787x`** (**`0.945x` / -5.5% vs docs/96**, **`0.929x` / -7.1% vs docs/95**).
  - Excl. `gc_traversal`/`create_gc_cycles` (`116`): `0.779x` -> **`0.748x`**.
  - Excl. all 3 GC-heap-size benches (`115`): `0.772x` -> **`0.742x`** (**1.35x faster than PGO+LTO CPython 3.14t** across 115 real benchmarks).
  - Standouts (`docs/96 -> docs/97`, `hir direct` vs `ceval`):
    **`fannkuch` `0.87x -> 0.17x` (-80.1%, 5.84x faster)**,
    **`nbody` `0.50x -> 0.29x` (-44.9%, 3.49x faster)**,
    **`scimark_fft` `0.36x -> 0.25x` (-35.0%, 4.03x faster)**,
    **`spectral_norm` `0.10x -> 0.07x` (-31.1%, 15.04x faster)**,
    **`raytrace` `0.47x -> 0.35x` (-28.7%, 2.88x faster)**,
    **`chaos` `0.36x -> 0.25x` (-28.0%, 3.99x faster)**,
    **`go` `0.66x -> 0.49x` (-26.1%, 2.05x faster)**,
    **`scimark_monte_carlo` `0.24x -> 0.19x` (-20.0%, 5.28x faster)**,
    **`tomli_loads` `0.64x -> 0.53x` (-16.9%, 1.87x faster)**,
    **`hexiom` `0.58x -> 0.50x` (-15.9%, 2.02x faster)**,
    **`coroutines` `0.85x -> 0.79x` (-14.6%)**,
    **`sqlalchemy_declarative` `1.09x -> 0.96x` (-12.2%, now faster than `ceval`)**,
    **`pyflate` `0.71x -> 0.63x` (-11.9%)**,
    **`deltablue` `0.58x -> 0.52x` (-8%)**,
    **`richards` `0.27x -> 0.25x` (4.00x faster)**.
- **All four `real` workloads & key `glue2` workloads hit all-time records:**
  - `http_ping` `0.58x/0.60x ->` **`0.56x/0.57x`**, `marshal` `0.36x/0.37x ->` **`0.34x/0.35x`**,
    `json_stream` `0.52x/0.57x ->` **`0.50x/0.53x`**, `sql_render` `0.38x/0.42x ->` **`0.38x/0.41x`**.
  - `glue2`: `attr_update` `0.73x/0.70x ->` **`0.39x/0.39x` (-45%)**, `dict_items` `0.97x/0.85x ->` **`0.57x/0.55x` (-41%)**,
    `type_checks` `0.17x ->` **`0.13x`**, `gen_pipeline` `0.82x ->` **`0.75x`**, `fstrings` `0.85x ->` **`0.79x`**,
    `try_except` `1.04x ->` **`0.93x`**.
- **Self-acceleration records on `arm64` and Full HIR->ASM:**
  - `arm64` QBE+ASM `--passes`: `8.078 s (0.713x)` -> **`7.452 s (0.668x, 1.50x faster)`** (**-7.7%**), `0` failed, `0` mismatches.
  - Full HIR->MIR->QBE->ASM (`amd64`): `24.289 s (0.845x)` -> **`21.727 s (0.755x)`** (**-10.5%**, recovering the entire docs/96 regression).
- **`paal/_rt/helpers.cc` shrank another -1,002 net lines (-32.0%) and -16 net `H(...)` (-35.6%):**
  - `3,134 lines / 45 H(...)` (docs/96) -> `+2` frameless helpers (`3,212 / 47`) -> **migrated 18 call, frame-push, attr, special-method, iter/send, periodic-check, and ABC/SGA typecheck helpers** to `paal/ll/{calls,typechecks}.py` -> **`2,132 lines / 29 H(...)`** (**-5,896 lines / -73.4%** and **-161 `H(...)` / -84.7%** since docs/95!).
  - Pure-Python `paal/ll/` now hosts **231 registered native stubs** across 10,766 lines.
- **All standing invariants preserved:** `paal/_rt/` flat at **4 `.cc` files**, `paal/rote` strictly independent of
  `paal/hir` (`0` imports), `qbe`/`asm` text parsing/rendering byte-identical on both `amd64` and `arm64`, Darwin
  `-U__linux__ -Wall -Wextra -Werror` 4/4 clean, real `qemu-aarch64` **365 passed / 1 skipped / 0 failed** (with
  `/tmp/paal-a64/tree` deleted on exit), and live runtime self-acceleration remains disabled.

**Environment & interpreter:** AMD Ryzen Threadripper 3960X (48 vcores; concurrency capped `<= 44`). Host interpreter:
**CPython 3.14.10t** (`--enable-shared --disable-gil --enable-optimizations --with-lto`, GCC 13.3.0 **PGO+LTO**).

---

## 1. Phase 1 Research: Where is compiled PAAL overhead actually coming from?

We built an in-process SIGPROF/timer native instruction sampler (`scratch/ipsampler.so`, resolving every sampled IP to
the exact JIT function, `paal/ll` stub, `entries.py` stub, `paal/_rt` symbol, or `libpython3.14t`/`libc`/`ld-linux`
symbol) plus hot-vs-cold MIR/disassembly audits (`scratch/prof_deep2.py`, `scratch/prof_phase15.py`) and profiled **22
representative workloads** on the docs/96 baseline (`1b76d70`).

### 1a. Hardware-sampled cycle breakdown across 22 workloads (pre-Wave 1 baseline)

| workload | JIT body | `paal/ll` | `_rt` C++ | `entries.py` | RC/dealloc | alloc/GC | CPython C-API | `ld-linux` TLS | `ceval` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `real:http_ping` | 18.5% | 6.1% | 5.7% | 3.1% | 6.7% | 5.0% | 20.5% | 1.7% | **1.2%** |
| `real:marshal` | 20.6% | 6.8% | 17.2% | 3.0% | 8.6% | 5.9% | 24.6% | 2.8% | **1.7%** |
| `real:json_stream` | 13.6% | 4.5% | 9.9% | 7.2% | 12.1% | 6.7% | 34.0% | 5.4% | **1.1%** |
| `real:sql_render` | 14.8% | 5.7% | 17.9% | 6.4% | 7.5% | 15.5% | 27.3% | 2.4% | **1.5%** |
| `selfaccel-qbe-amd64` | 28.0% | 14.3% | 3.0% | 2.1% | 9.7% | 7.6% | 12.4% | 2.0% | **7.1%** |
| `pyperf:deltablue` | 29.7% | 6.1% | 3.9% | 3.8% | 3.3% | 23.3% | 19.9% | 2.2% | **1.0%** |
| `pyperf:richards` | 52.8% | 27.0% | 8.1% | 5.5% | 2.6% | 0.0% | 2.2% | 1.6% | **0.0%** |
| `pyperf:raytrace` | 22.8% | 4.3% | 2.5% | 7.0% | 21.2% | 8.0% | 22.5% | 7.8% | **0.1%** |
| `pyperf:fannkuch` | 11.4% | 6.6% | 0.0% | 0.0% | 15.3% | 5.3% | 47.7% | 9.6% | **0.0%** |
| `pyperf:nbody` | 36.8% | 7.1% | 0.0% | 0.0% | 20.9% | 0.0% | 20.6% | 8.1% | **0.0%** |
| `pyperf:go` | 38.3% | 13.7% | 10.6% | 13.0% | 3.3% | 1.6% | 12.9% | 2.2% | **2.8%** |
| `pyperf:hexiom` | 22.2% | 7.1% | 13.3% | 2.5% | 3.8% | 1.9% | 39.6% | 3.6% | **1.4%** |
| `pyperf:sqlalchemy_decl` | 10.9% | 5.2% | 8.5% | 2.3% | 6.1% | 4.1% | 34.1% | 2.8% | **2.6%** |
| `pyperf:django_template` | 17.7% | 4.5% | 12.6% | 7.6% | 9.2% | 6.6% | 34.7% | 5.4% | **0.0%** |
| `pyperf:chameleon` | 11.4% | 1.1% | 9.9% | 4.8% | 5.2% | 4.1% | 51.9% | 5.0% | **0.0%** |
| `pyperf:html5lib` | 15.0% | 6.8% | 2.7% | 6.3% | 5.2% | 14.1% | 39.5% | 2.6% | **0.0%** |
| `pyperf:generators` | 20.6% | 1.5% | 1.3% | 21.0% | 14.6% | 6.0% | 25.6% | 7.4% | **0.6%** |
| `pyperf:tomli_loads` | 15.7% | 22.5% | 3.9% | 3.5% | 13.9% | 2.2% | 28.4% | 6.6% | **0.5%** |
| `pyperf:pyflate` | 25.9% | 6.1% | 0.2% | 3.5% | 11.5% | 4.6% | 35.1% | 2.3% | **4.0%** |
| `pyperf:sqlglot_norm` | 14.7% | 4.2% | 8.0% | 4.3% | 7.2% | 15.6% | 21.7% | 3.1% | **1.3%** |
| `pyperf:coroutines` | 18.1% | 1.2% | 13.5% | 9.5% | 18.2% | 10.6% | 18.4% | 6.1% | **4.5%** |
| `pyperf:docutils` | 6.0% | 2.6% | 4.4% | 2.0% | 4.6% | 26.8% | 38.7% | 1.9% | **0.4%** |

*(Remaining share to 100% is `libc.so.6` / `libm.so.6` / syscalls such as socket I/O in `http_ping`, `memmove`/`malloc`
internals, and `libm` `pow`/`sqrt` in `nbody`.)*

### 1b. Direct answers to the key architectural questions

#### Q1: Is compiled PAAL code still exiting to the interpreter (`ceval`)? Is it closures? Callbacks?
- **Interpreter exits (`ceval`) are NOT the bottleneck.** Across the 22 workloads, `ceval` accounted for **0.0%–2.8%**
  of cycles (median **1.1%**, literally **0.0%** in `richards`, `fannkuch`, `nbody`, `django_template`, `chameleon`,
  `html5lib`, and **0.1%–0.6%** in `raytrace`, `docutils`, `tomli_loads`, `generators`). Only `coroutines` (`4.5%`),
  `pyflate` (`4.0%`), and `selfaccel` (`7.1%`, almost all from `_Amd64Isel.amd64_isel` deopts) exceeded 3%.
- **Where the small remaining exits occur:**
  1. **C-to-Python callbacks** (`list.sort(key=...)`, `re.sub(fn, ...)`, `map`/`filter`, C-extension callbacks in
     `sqlalchemy`/`asyncio`/`xml.etree`): C code enters via `PyObject_Vectorcall` -> `PyEval_EvalFrameDefault`
     (re-entering JIT via `paal_eval_frame` in `hir direct`, but paying a full C-to-frame transition on every call).
  2. **Unsupported rare opcodes or unsettled deopt storms:** `LOAD_BUILD_CLASS`, `MATCH_CLASS`, `CALL_INTRINSIC_2`
     (only 7 of 6,687 functions across all of `paal/`), or a hot polymorphic/overflowing bytecode site.
- **Closures:** Closures do **not** exit to `ceval` (`LOAD_DEREF`/`STORE_DEREF`/`LOAD_CLOSURE`/`MAKE_FUNCTION` are all
  compiled), but closure cells prevent scalar promotion, currently exclude functions from `fast_frameless_entry`, and
  force heap `PyCellObject` + `PyFunctionObject` allocations when created in hot loops (`chameleon`, `django_template`,
  `asyncio`).

#### Q2: Then where IS all the remaining overhead coming from?
Five concrete, measured buckets dominated execution before Waves 1–5:
1. **CPython C-API + Allocator/GC + Free-Threaded `libpython3.14t` `__tls_get_addr` (`35%–70%` of total cycles):**
   - Because CPython 3.14t (`--enable-shared --disable-gil`) uses `general-dynamic` TLS inside `libpython3.14t.so.1.0`,
     every C-API call (`PyFloat_FromDouble`, `float_dealloc`, `_Py_MergeZeroLocalRefcount`, `list_ass_slice`,
     `_PyObject_GC_New`) hits **`__tls_get_addr`** — burning **5.0%–9.6%** of total wall time alone in `fannkuch`
     (9.6%), `nbody` (8.1%), `raytrace` (7.8%), `generators` (7.4%), `tomli_loads` (6.6%), `coroutines` (6.1%),
     `json_stream` (5.4%), `django_template` (5.4%), `chameleon` (5.0%)!
   - Meanwhile PAAL *already holds `tstate` in a pinned callee-saved register* (`r12`/`x19`). Every C-API fast path
     moved into inline MIR / `paal/ll` (per-thread freelists, `VirtualRecord`, list slices, compact `str[i]`, ASCII
     bitmask membership, `sqrtsd`/`fsqrt`) pays **zero `__tls_get_addr`**!
   - On heap-heavy benchmarks (`docutils` 26.8% alloc/GC with **14.9%** in `_mi_heap_area_visit_blocks` alone,
     `deltablue` 23.3%, `sqlglot` 15.6%, `sql_render` 15.5%, `html5lib` 14.1%), allocating standard GC-tracked
     `PyObject`s triggers mimalloc heap walks during cyclic GC.
2. **Eager physical frame pushing & call/generator stubs (`13%–24%` in call-heavy workloads):**
   - `sql_render` (`24.3%` in `_rt` + `entries.py`), `go` (`23.6%`: `entry:CALL_KNOWN` 9.9% + `PaalGlobalWatch`
     `std::_Hashtable::find` 5.3%), `coroutines` (`23.0%`: `SEND_STUB` 9.5% + `make_gen_direct` 7.8%), `generators`
     (`21.0%`), `django_template` (`20.2%`), `marshal` (`20.2%`), `json_stream` (`17.1%`), `hexiom` (`15.8%`),
     `richards` (`13.6%`: `paal_hir_push_callee` 6.7% + `CALL_KNOWN` 5.5%).
   - Disassembly revealed why: `entry:CALL_KNOWN` was **1,088 bytes / 276 instructions**, `entry:CALL_BOUND` was
     **1,200 bytes / 322 instructions**, and `entry:SEND_STUB` was **1,024 bytes / 181 instructions**.
3. **Free-threaded locking & shared-refcount contention in single-threaded programs:**
   - Even when only one Python thread exists, CPython 3.14t forces `ob_tid` checks + `_Py_MergeZeroLocalRefcount`
     (`11.3%` in `nbody`, `8.4%` in `raytrace`, `6.1%` in `tomli_loads`, `5.8%` in `fannkuch`, `5.7%` in `generators`)
     and `PyMutex` atomic CAS on every container/attribute write.
4. **Short-lived object allocation (`Vector`, slices, boxed floats) & missed dunder inlining:**
   - `nbody` spent `15.5%` in `PyFloat_FromDouble` + `8.7%` `float_dealloc` + `11.3%` `_Py_MergeZeroLocalRefcount` +
     `6.6%` `libm` (`** 0.5`). `raytrace` spent `8.7%` `PyFloat_FromDouble` + `6.1%` `subtype_dealloc` + `8.4%`
     `_Py_MergeZeroLocalRefcount` because `Vector.__add__`/`__sub__`/`__mul__` were not spliced and `VirtualRecord`
     could not survive across `resumed` join blocks. `fannkuch` spent `47.7%` in C-API (`list_ass_slice_lock_held` 7.6%
     + `list_slice_subscript` 6.6%) on its `perm[:k+1] = perm[k::-1]` prefix reverse.
5. **Cold leaving-stub code bloat blocking `inline_fast` & I-cache:**
   - Before Wave 1, **64%–82%** of MIR ops in hot functions were duplicated cold deopt/leaving stubs:
     `richards:schedule` was **188 KB** (`82.0%` cold, `160` leaving stubs, `inline_fast=False`); `HandlerTask.fn` was
     **118 KB** (`80.1%` cold, `inline_fast=False`); `deltablue:Planner.add_propagate` was **110 KB** (`76.3%` cold,
     `inline_fast=False`).

#### Q3: Are frames more or less fully lazy now like HotSpot?
- **Before Wave 3 (docs/96): NO.** Frames were lazy *only* for **spliced (inlined)** callees. Every **non-spliced**
  Python-to-Python call (recursion in `go`, virtual dispatch in `richards`/`deltablue`/`sql_render`/`django_template`,
  medium helpers above the inline budget) still eagerly allocated a full `_PyInterpreterFrame` on `tstate->datastack`,
  wrote every header field, copied arguments to `localsplus`, linked `tstate->current_frame`, ran the callee, and
  unlinked & `SrXClose`-looped every local on return.
- **After Wave 3 (`95c39f9`, `fast_frameless_entry`): True HotSpot-style lazy frames for eligible calls.**
  - Compact optimizing-tier functions (`0..4` positional args, `<= 48` blocks, `<= 24 KB`, no cells/freevars/varargs/
    defaults/generators/exception tables) compile a second register-passing entry point:
    `fast_entry(tstate, func, tid, a0..a_{n-1}) -> PyObject* | 2 (DEOPT) | 4 (RESUME) | NULL`.
  - On the hot path: **zero `_PyInterpreterFrame` allocation/linking/teardown, zero `localsplus` zero-fill or `SrXClose`
    loop** (read-only arg locals stay in registers as borrowed stackrefs `a_i | Py_TAG_DEFERRED`), **zero caller stack
    flush**, and single-branch return check (`u64(res) > 4`).
  - On any cold exit (`Leave`, `Raise`, cold `Release` finalizer, `BackEdge` periodic check, or nested frameless exit),
    each frameless frame pushes its live locals/stack onto the per-thread `paal_tls_frameless_deopt` stack via
    `paal_hir_frameless_push_deopt` and returns `4`; the outermost framed caller invokes `paal_hir_frameless_finish` to
    materialize real `_PyInterpreterFrame`s in outermost-to-innermost order and resume in CPython — directly analogous
    to HotSpot's deoptimization frame reconstruction.
- **What STILL forces an eager physical frame today (the remaining gap to 100% HotSpot laziness):**
  1. Functions with `> 4` args, `*args`/`**kwargs`, defaults, keyword calls, `try`/`except` tables, or closures
     (`co_cellvars`/`co_freevars`).
  2. Generators & coroutines (each `MakeGen1` still heap-allocates a `PyGenObject` with an embedded `_PyInterpreterFrame`
     via `_PyObject_GC_NewVar`, accounting for 21–23% of cycles in `generators`/`coroutines`).
  3. C-to-Python callbacks and arbitrary framed callees that might inspect `sys._getframe()`.

#### Q4: Would judicious departures from strict interpreter semantics unlock V8/HotSpot-level general code perf?
**Core conclusion: We do NOT need to break CPython semantics to close the gap to V8/HotSpot.** Nearly 100% of the
measured gap is **object representation & call/C-API ABI**, not strict Python semantics, and can be closed with
**guarded, spec-compliant optimizations** backed by watchers and cold-path materialization/deopt:
- **Already proven in Waves 2–4 (zero semantic breakage):**
  1. Single-threaded lock-free mode (`paal_st_head` check -> zero atomic CAS until a 2nd thread spawns).
  2. Per-thread `tstate->freelists.{floats,ints}` inline boxing/recycling (zero `__tls_get_addr`).
  3. `VirtualRecord` escape analysis with exact cold-path materialization.
  4. Lock-free 4096-bit bloom filter in `PaalGlobalWatch`.
- **Highest-ROI next guarded breakthroughs (still 100% CPython-compliant):**
  1. **Hidden-class unboxed instance fields (V8/PyPy maps):** Store `float`/`int` fields unboxed in per-class shadow
     slots (guarded by type/attr watchers, boxing lazily on C-API reads), eliminating per-store float boxing in OOP
     kernels (`nbody`, `raytrace`, `richards`, `deltablue`).
  2. **Unboxed homogeneous list strategies (`list[int]`, `list[float]`):** Eliminate per-element boxing/type-guards in
     numeric list loops (`scimark`, `spectral_norm`, `fannkuch`, `pyflate`).
  3. **Generator & closure escape analysis:** Scalar-replace single-consumer generators/iterators and loop-local closures
     onto stack/registers instead of `_PyObject_GC_NewVar` (`generators`, `coroutines`, `asyncio`, `chameleon`).
  4. **Full-chain frameless ABI + 2–4-way Polymorphic Inline Caches (PICs):** Extend `fast_frameless_entry` to arbitrary
     arity, defaults, and `try/except` + inline polymorphic method/attr PICs (`richards`, `deltablue`, `sqlglot`,
     `django_template`, `docutils`, `sqlalchemy`).
  5. **Continue inlining CPython C-API fast paths into `paal/ll`:** Eliminate `__tls_get_addr` and C-call overhead on
     hot string/bytes/tuple/object-alloc operations.
- **True semantic relaxations (and why we recommend NOT taking them):**
  - Relaxing `__del__`/weakref destruction timing for classes *with* finalizers breaks CPython resource-cleanup idioms,
    whereas our `no_fin`/quiet-release analysis already captures the win safely for all finalizer-free types.
  - Relaxing arbitrary-precision `int` overflow checks saves `< 0.5` cycles/op (59-bit `Rep.INT` + predicted-not-taken
    `jo` is already practically free).
  - Assuming immutable globals/methods is already solved safely via `PaalGlobalWatch` and `PyType_Watch`.

---

## 2. Five Implementation Waves (`e36357c..fb67d6d`)

1. **Wave 1 (`e36357c`) — Cold leaving-stub deduplication, fast `hir_first`, and unblocking `inline_fast`:**
   - Keyed `_leave_labels` structurally by value instead of `id(state)`, shared top-level leaving flush bodies via a
     cold offset slot, and shared `_emit_resumed_exit` tails per outermost spliced call site (`richards:schedule`
     leaving stubs `160 -> 86`, cold MIR blocks `1,518 -> 954`; `HandlerTask.fn` cold blocks `-48%`; `Plan.execute` `-40%`).
   - Compiled first-tier `hir_first` functions with `inline_refcounts=False` and fast QBE pass pipeline (`fast=True`,
     skipping `load_opt`, `ifconvert`, `rematerialize`, `place_compares`, `sink_cold_spills`).
   - Raised `Lowerer._is_compact` (`80 -> 260`) and `_is_small` (`12 -> 24`), unblocking inline attribute/list fast paths
     in `richards:schedule` and `deltablue:Planner.add_propagate`.
2. **Wave 2 (`df77ed1`) — Single-threaded lock-free fast paths, per-thread freelists, and global-watch bloom filter:**
   - Added a 4096-bit lock-free bloom filter to `PaalGlobalWatch` so unwatched dict writes skip `std::unordered_map`
     probing in O(1) (`go` `std::_Hashtable::find` eliminated).
   - Added `paal_st_head` single-threaded fast-path gate (1 pointer check against `tstate` -> zero `PyMutex` CAS or shared
     refcount locks when single-threaded, automatically invalidated on 2nd thread creation).
   - Added per-thread `tstate->freelists.{floats,ints}` fast boxing and recycling directly in MIR / `paal/ll` (zero
     `__tls_get_addr` or `PyFloat_FromDouble`/`float_dealloc` calls).
3. **Wave 3 (`95c39f9`) — Frameless register-passing direct entries (`paal/hir/lowering/frameless.py`):**
   - Implemented `fast_frameless_entry` + `paal_hir_frameless_push_deopt` / `paal_hir_frameless_finish` for compact
     `0..4`-arg optimizing-tier functions (supports nested recursion, spliced callees, exact recursion limits, `Raise`
     tracebacks, `Release` finalizers via `pending_drop`, `IsInstance`, `CallRecord`, monitoring, and leaf deopt-storm
     despecialization).
   - Tracked live fast-entry `PaalCodeState`s on an intrusive `paal_fast_states_head` list cleared on uninstall/fresh,
     removing the redundant `live_generation` check from every `fast_direct_entry`, `fast_gen_entry`, and
     `fast_frameless_entry`.
   - Upgraded `ll_local_int` / `ll_local_float` to small-int tagged borrows and per-thread freelists.
4. **Wave 4 (`dfcf2b3`) — `VirtualRecord` escape analysis, dunder binop splicing, inline `sqrtd`, ASCII bitmasks, and slice/contains fast paths:**
   - Extended `VirtualRecord` escape analysis (`paal/hir/passes/escape.py`) across `resumed` join blocks (including
     unboxed `Resumed` blocks), `StoreLocal`/`SwapLocal`, `Dup`, and stolen owned fields (`raytrace`, `chaos`).
   - Added user-class dunder `BINARY_OP` splicing (`+`, `-`, `*`, `/`) so `Vector` arithmetic splices inline and
     scalar-replaces via `VirtualRecord`.
   - Added hardware `sqrtd` (`sqrtsd`/`fsqrt` across MIR/QBE/amd64/arm64), `** p` strength reduction (`0.5`, `-0.5`,
     small integer powers), and `math.sqrt` lifting to `FloatSqrt` (`spectral_norm 0.07x`, `nbody 0.29x`, `raytrace 0.35x`).
   - Added 128-bit ASCII bitmask membership for `Const(frozenset)` (`tomli_loads 0.53x`), compact 1/2/4-byte inline
     `str[i]`, `ContainsListInt` / `list` containment (`hexiom 0.50x`), `array.array('B'/'b'/'H'/'h'/'I')` store, stepped
     list slices, `StoreListSlice`, fused in-place `ListReversePrefix` (`fannkuch 0.17x`, **-80.1%**!), lock-free
     single-threaded `paal_load_global`, and mixed 64-bit `&`.
5. **Wave 5 (`e4e6b49`, `7a4066e`, `fb67d6d`) — Migrate 18 more C++ helpers to `paal/ll/{calls,typechecks}.py` & stabilization:**
   - Migrated **18 C++ helpers** out of `paal/_rt/helpers.cc` (`-1,080 lines`, `47 -> 29 H(...)`) into two new pure-Python
     MIR modules:
     - `paal/ll/typechecks.py` (627 lines): `paal_load_class`, `paal_isinstance`, `paal_isinstance_remembered`,
       `paal_issubclass`, `paal_issubclass_remembered`, plus relocated `paal_isinstance_site4` and `ll_isinstance_abc_site`
       from `paal/ll/runtime.py`; all cache tables (`plain_class_cache`, `abc_submeta_cache`, `abc_yes`, `abc_no`,
       `abc_generation`, `abc_mutex`) live in module-pinned Python ctypes buffers (`helpers.cc` keeps only one-time
       `paal_abc_setup`/`paal_sga_setup` populating `PaalAbcSgaState`).
     - `paal/ll/calls.py` (707 lines): `paal_call`, `paal_make_gen1`, `paal_call_known`, `paal_call_known_defaults`,
       `paal_call_bound`, `paal_call_getter`, `paal_getattr`, `paal_getattr_site`, `paal_load_special`, `paal_for_iter`,
       `paal_send`, `paal_check_periodic`, `paal_check_pending` (pure-Python `_ll_frame_push`, `_has_stack_space`,
       inline `_Py_qsbr_quiescent_state`, zero-variadic `TypeError` formatting for full arm64/Darwin ABI parity).
   - Fixed `UNARY_NEGATIVE` `big_ints` support in `lifter.py`, restored `direct_big` promotion ahead of `can_reprofile`
     in `engine.py` (preserving both 1-compile >59-bit promotion and `int -> float` reprofiling), guarded `WeakrefNew` in
     `frameless.py`/`calls.py`, and preserved spliced `inline_attr_sites` `managed_dict` promotion.

---

## 3. `paal/_rt/helpers.cc` shrink trajectory

| Milestone | `helpers.cc` lines | `H(...)` entries | Change vs previous | Cumulative vs docs/95 |
|---|---:|---:|---|---|
| `495d52b` (docs/95) | 8,028 | 190 | baseline | baseline |
| `44f623a` (docs/96) | 3,134 | 45 | -4,894 (-61.0%) / -145 (-76.3%) | -61.0% / -76.3% |
| `95c39f9` (Wave 3) | 3,212 | 47 | +78 / +2 (bloom filter + 2 frameless C deopt helpers) | -60.0% / -75.3% |
| **`fb67d6d` (docs/97)** | **2,132** | **29** | **-1,080 (-33.6%) / -18 (-38.3%)** (net vs docs/96: **-1,002 / -16**) | **-73.4% / -84.7%** |

### What remains in `paal/_rt/helpers.cc` (29 `H(...)` entries)
Every remaining entry is clean, minimal C++ runtime/ABI/test infrastructure:
- **12 HIR direct-entry / frameless / callee-frame / feedback primitives:** `paal_hir_push_callee`,
  `paal_hir_leave_callee`, `paal_hir_own_pushed`, `paal_hir_finish_pushed`, `paal_hir_frameless_push_deopt`,
  `paal_hir_frameless_finish`, `paal_hir_note_resume`, `paal_hir_direct_deopt`, `paal_hir_direct_leave`,
  `paal_hir_gen_ended`, `paal_hir_send_ended`, `paal_feedback_note_type`
- **7 unit-test helpers:** `return_42`, `incref`, `decref`, `binary_add`, `load_fast_newref`, `load_const_newref`,
  `code_state_matches_frame`
- **6 complex call/vectorcall/kwargs/ex helpers:** `paal_call_py`, `paal_call_kw_py`, `paal_call_function_ex`,
  `paal_rt_call_vec`, `paal_rt_call_ex`, `paal_rt_call_map_ctor`
- **3 atomic / CAS refcount primitives:** `paal_close_shared_quiet`, `paal_try_incref_compare`,
  `paal_try_incref_compare_strong`
- **1 global-watch refill helper:** `paal_global_watch_refill_in`

Pure-Python `paal/ll/` now totals **10,766 lines** across 12 modules + tests with **231 registered native stubs** (up
from 8,753 lines / 205 stubs in docs/96).

---

## 4. Quiet-machine `pyperformance` results (`44f623a` docs/96 -> `fb67d6d` docs/97)

Identical quiet-machine settings as docs/95 and docs/96 (`--columns "ceval,hir direct"`, `values=5`, `warmups=2`,
`min-time=0.1s`, `threshold=2`, `compile-workers=8`, `settle-timeout=60s`, `timeout=180s`, `PYTHONHASHSEED=0`, PGO+LTO
CPython 3.14.10t). Ratios `< 1.00x` mean faster than `ceval`.

### 4a. Headline summary (`hir direct`)

| metric | docs/95 (`1bd93ae`) | docs/96 (`44f623a`) | **docs/97 (`fb67d6d`)** | **change vs docs/96** |
|---|---:|---:|---:|---:|
| MANIFEST benchmarks ok\* | 99 / 99 | 98 / 99 | 98 / 99 | `dask` 100% ok (`ceval`+`hir`); `sympy` timeout\* |
| geomean vs `ceval` (in-process, all ok) | 0.844x (122) | 0.816x (117) | **0.787x (118)** | **-3.6% ratio / -5.5% common** |
| geomean vs `ceval` (excl. `gc_traversal`/`create_gc_cycles`) | 0.807x (120) | 0.779x (115) | **0.748x (116)** | **sub-0.75x milestone** |
| geomean vs `ceval` (excl. all 3 GC-heap-size benches) | 0.802x (119) | 0.772x (114) | **0.742x (115)** | **1.35x faster than `ceval`** |
| geomean vs `ceval` (all, incl. cold startup `[cmd]`) | 0.882x (126) | 0.857x (121) | **0.831x (122)** | **-4.9% common** |
| **apples-to-apples geomean (common in-process, 118)** | `0.929x` (-7.1% vs 95) | `1.000x` | **`0.945x` (-5.5% vs 96)** | **-5.5% single-session win** |
| in-process faster / slower than `ceval` | 82 / 40 | 86 / 31 | 80 / 38 | — |

*\*Notes on `pyperformance` run diagnostics (`30,693` compiles, `12,823` opt, `140,388 KB` code):*
1. `sympy` passed 4/4 immediately after Wave 1 (`e36357c`), then Waves 3–5 added `fast_frameless_entry` second-entry
   compiles and 18 lazily-compiled `paal/ll/{calls,typechecks}.py` stubs, pushing `sympy`'s large warmup just back over
   the 180s timeout (and leaving 8 heavy-warmup suites in `still_compiling`, notably `sqlglot_v2_optimize`
   `0.64x -> 0.92x`). Caching/pre-compiling `paal/ll` stubs and gating `fast_frameless_entry` compilation by actual call
   heat is the #1 follow-up for docs/98.
2. 3 non-fatal compile-time refusals (`0.01%` of 30,693 compiles; gracefully fell back to `ceval`, zero crashes):
   `docutils` `HTMLTranslator.visit_comment` and `Line.state_correction` (`KeyError: 3`), and `sphinx`
   `SpecializedBody.invalid_input` (`QbeParseError` on `%__no_bytecode__`).

### 4b. Geometric mean by `pyperformance` tag (`hir direct`)

| tag | docs/95 | docs/96 | **docs/97** |
|---|---:|---:|---:|
| `tag:math` | 0.720x (3) | 0.694x (3) | **0.558x (3)** |
| `tag:other` | 0.758x (59) | 0.723x (54) | **0.689x (55)** |
| `tag:serialize` | 0.890x (25) | 0.808x (25) | **0.802x (25)** |
| `tag:regex` | 0.958x (4) | 0.903x (4) | 0.946x (4) |
| `tag:template` | 0.962x (4) | 0.993x (4) | **0.962x (4)** |
| `tag:asyncio` | 1.011x (21) | 1.041x (21) | **1.013x (21)** |
| `tag:apps` | 1.086x (7) | 1.106x (7) | 1.117x (7) |
| `tag:startup` | 3.822x (3) | 3.993x (3) | 4.526x (3) |

### 4c. Standout speedups vs docs/96 (`pyperf_96.json` -> `pyperf_97.json`, `hir direct`)

| benchmark | `ceval` | docs/96 -> **docs/97** | speedup vs `ceval` | B/A vs docs/96 | primary drivers |
|---|---:|---:|---:|---:|---|
| `fannkuch` | 488.45 ms | 0.87x -> **0.17x** | **5.84x** | **0.20x (-80.1%)** | Fused in-place `ListReversePrefix`, `StoreListSlice`, stepped slices |
| `nbody` | 150.56 ms | 0.50x -> **0.29x** | **3.49x** | **0.55x (-44.9%)** | Inline `sqrtd` / `** p` strength reduction, per-thread float freelist, lock-free ST |
| `scimark_fft` | 438.06 ms | 0.36x -> **0.25x** | **4.03x** | **0.65x (-35.0%)** | Per-thread float freelist, inline `sqrtd`, lock-free list/array fast paths |
| `spectral_norm` | 136.27 ms | 0.10x -> **0.07x** | **15.04x** | **0.69x (-31.1%)** | `math.sqrt` -> `FloatSqrt` (`sqrtsd`), frameless calls, per-thread float freelist |
| `raytrace` | 328.18 ms | 0.47x -> **0.35x** | **2.88x** | **0.71x (-28.7%)** | `VirtualRecord` across `resumed`, dunder binop splicing, `math.sqrt` `FloatSqrt`, float freelist |
| `chaos` | 70.81 ms | 0.36x -> **0.25x** | **3.99x** | **0.72x (-28.0%)** | `VirtualRecord` escape analysis, frameless calls, float freelist |
| `async_tree_memoization` | 471.61 ms | 1.34x -> **1.12x** | 0.89x | **0.73x (-27.0%)** | Lock-free ST paths, global-watch bloom filter, `paal/ll` call stubs |
| `go` | 122.69 ms | 0.66x -> **0.49x** | **2.05x** | **0.74x (-26.1%)** | `fast_frameless_entry` (`Square.find`/`Board.useful`), `PaalGlobalWatch` bloom filter |
| `btree_gc_only` | 38.58 ms | 2.34x -> **1.83x** | 0.55x | **0.77x (-22.6%)** | Cold-stub dedup, fast `hir_first` |
| `scimark_monte_carlo` | 81.24 ms | 0.24x -> **0.19x** | **5.28x** | **0.80x (-20.0%)** | `fast_frameless_entry`, lock-free ST, float freelist |
| `many_optionals` | 11.32 ms | 0.95x -> **0.77x** | **1.29x** | **0.81x (-18.7%)** | `fast_frameless_entry`, lock-free ST |
| `tomli_loads` | 2.219 s | 0.64x -> **0.53x** | **1.87x** | **0.83x (-16.9%)** | 128-bit ASCII `frozenset` bitmask, compact `str[i]`, `fast_frameless_entry` |
| `hexiom` | 6.00 ms | 0.58x -> **0.50x** | **2.02x** | **0.84x (-15.9%)** | `ContainsListInt` / list containment, `fast_frameless_entry`, lock-free ST |
| `base32_large` | 544.62 ms | 0.83x -> **0.72x** | **1.39x** | **0.84x (-15.7%)** | Lock-free ST, inline slice/list paths |
| `genshi_text` | 27.03 ms | 1.41x -> **1.20x** | 0.83x | **0.84x (-15.6%)** | Cold-stub dedup, lock-free ST, `paal/ll/calls.py` |
| `coroutines` | 25.38 ms | 0.85x -> **0.79x** | **1.26x** | **0.85x (-14.6%)** | `paal_fast_states_head` (dropped `live_generation` check), `paal/ll/calls.py` |
| `sphinx` | 505.75 ms | 1.36x -> **1.21x** | 0.82x | **0.87x (-13.3%)** | Fast `hir_first`, cold-stub dedup, lock-free ST |
| `sqlalchemy_declarative` | 110.76 ms | 1.09x -> **0.96x** | **1.04x** | **0.88x (-12.2%)** | Fast `hir_first`, `fast_frameless_entry`, lock-free ST |
| `float` | 78.05 ms | 0.67x -> **0.60x** | **1.67x** | **0.88x (-12.0%)** | Per-thread float freelist, `VirtualRecord` |
| `pyflate` | 467.22 ms | 0.71x -> **0.63x** | **1.59x** | **0.88x (-11.9%)** | `StoreListSlice`, `fast_frameless_entry`, lock-free ST |
| `sqlglot_v2_parse` | 1.38 ms | 0.90x -> **0.79x** | **1.26x** | **0.88x (-11.6%)** | `fast_frameless_entry`, compact `str[i]`, ASCII bitmask |
| `base85_large` | 453.83 ms | 0.74x -> **0.69x** | **1.45x** | **0.89x (-11.0%)** | Lock-free ST, `paal/ll` inlining |
| `html5lib` | 67.63 ms | 0.89x -> **0.80x** | **1.24x** | **0.89x (-10.6%)** | Compact `str[i]`, ASCII bitmask, lock-free ST |
| `scimark_sor` | 135.53 ms | 0.12x -> **0.11x** | **8.95x** | **0.90x (-10.2%)** | Per-thread float freelist, lock-free array/list |
| `deltablue` | 3.34 ms | 0.58x -> **0.52x** | **1.92x** | **0.92x (-8.0%)** | `inline_fast` unblocked, `fast_frameless_entry`, lock-free ST |
| `logging_silent` | 93 ns | 0.19x -> **0.17x** | **6.06x** | **0.92x (-8.5%)** | `fast_frameless_entry`, `paal_fast_states_head` |
| `scimark_sparse_mat_mult` | 7.04 ms | 0.49x -> **0.44x** | **2.27x** | **0.92x (-8.0%)** | Float freelist, lock-free array/list |
| `richards` | 55.86 ms | 0.27x -> **0.25x** | **4.00x** | **0.97x (-3.2%)** | `inline_fast` unblocked (`schedule` / `HandlerTask.fn`), cold-stub dedup |

Fastest 20 `hir direct` ratios across the full suite:
`spectral_norm=0.07x` (15.0x), `scimark_sor=0.11x` (9.0x), `scimark_lu=0.16x` (6.4x), `logging_silent=0.17x` (6.1x),
`fannkuch=0.17x` (5.8x), `scimark_monte_carlo=0.19x` (5.3x), `crypto_pyaes=0.21x` (4.8x), `scimark_fft=0.25x` (4.0x),
`richards=0.25x` (4.0x), `chaos=0.25x` (4.0x), `richards_super=0.27x` (3.7x), `nbody=0.29x` (3.5x),
`raytrace=0.35x` (2.9x), `ascii85_small=0.44x` (2.3x), `scimark_sparse_mat_mult=0.44x` (2.3x), `ascii85_large=0.47x`
(2.1x), `go=0.49x` (2.05x), `hexiom=0.50x` (2.02x), `deltablue=0.52x` (1.92x), `tomli_loads=0.53x` (1.87x).

---

## 5. Quiet-machine self-acceleration & `real`/`glue`/`glue2` results (`fb67d6d`)

### 5a. Live QBE + ASM backend (43 real `.ssa.xz` jitcases, `--warmup 5 --repeats 3 --workers 8`)

| target & mode | `ceval` | docs/96 `hir` (`44f623a`) | **docs/97 `hir` (`fb67d6d`)** | **docs/97 ratio** | **vs docs/96** | failed | deopts (meas) | mismatches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **`amd64` pure** | 9.982 s | 6.491 s (0.634x) | 6.765 s | 0.678x (1.48x) | +4.2%\* | **0** | 46,444 | **0** |
| **`amd64` `--passes`** | 10.074 s | 6.503 s (0.640x) | 7.074 s | 0.702x (1.42x) | +8.8%\* | **0** | 46,879 | **0** |
| **`arm64` pure** | 11.017 s | 7.626 s (0.688x) | **7.555 s** | **0.686x (1.46x)** | **-0.9%** | **0** | 130,133 | **0** |
| **`arm64` `--passes`** | 11.155 s | 8.078 s (0.713x) | **7.452 s** | **0.668x (1.50x)** | **-7.7% (new record)** | **0** | 151,335 | **0** |

*\*Note on `amd64` QBE+ASM:* Almost all core passes improved (`gvn 0.79x -> 0.47x`, `sink_cold_spills 0.60x -> 0.42x`,
`fill_alias 0.60x -> 0.52x`, `coalesce 0.60x -> 0.54x`, `ssa 0.60x -> 0.57x`, `gcm 0.61x -> 0.59x`,
`fill_live 0.82x -> 0.80x`, `fill_use 0.75x -> 0.74x`), and `_Amd64Isel.amd64_isel` dropped from `23,901` deopts down to
`43`! However, `reuse_slots` (`1.02x -> 1.56x`, `+10,957` deopts in `reuse_slots.<locals>.access`) and
`ImmRole.matches`/`ImmRole._wrapped` (`+25,581` combined deopts in `other`, `0.62x -> 0.85x`) — plus `_rotate_right`
(`+76,782` deopts) and `fill_live` (`1.40x`) on `arm64` — picked up fresh deopts on wide bitops (`ret=3`) that are
immediate targets for docs/98.

### 5b. Full HIR -> MIR -> QBE -> ASM Compiler Self-Acceleration (30 funcs, `amd64`, `--warmup 3 --repeats 2`)
- `ceval`: `28.763 s (1.000x)` -> `hir`: **`21.727 s (0.755x)`** (**-10.5% vs docs/96 `24.289 s / 0.845x`**,
  `compiled=1,435 (hir=1,353)`, `failed=1`, `deopts_meas=59,144`).

### 5c. Offline self-compile census (`x/selfcompile.py --arch both --jobs 16`)
- **6,680 / 6,687 code objects compiled (99.9%)**, **0 errors** (7 expected refusals: `5 LOAD_BUILD_CLASS`,
  `1 CALL_INTRINSIC_2`, `1 MATCH_CLASS`; `352,403` typed HIR ops / `84,239` Generic).

### 5d. `x/hirbench.py` (`real`, `glue`, `glue2`, quiet machine)

| workload | `ceval` | **`hir direct`** | `hir no hook` | **`hir direct` / `ceval`** (docs/96) | `hir no hook` / `ceval` (docs/96) |
|---|---:|---:|---:|---:|---:|
| `http_ping` | 9,380,984 ns | **5,251,847 ns** | **5,317,646 ns** | **0.56x** (0.58x) | **0.57x** (0.60x) |
| `marshal` | 4,822,120 ns | **1,642,913 ns** | **1,683,808 ns** | **0.34x** (0.36x) | **0.35x** (0.37x) |
| `json_stream` | 6,223,283 ns | **3,134,148 ns** | **3,313,989 ns** | **0.50x** (0.52x) | **0.53x** (0.57x) |
| `sql_render` | 5,130,781 ns | **1,971,097 ns** | **2,101,535 ns** | **0.38x** (0.38x) | **0.41x** (0.42x) |

*(Note: `IoPipeline._terminal_inbound` hit 1 non-fatal compile refusal `QbeCheckError: unexpected None` in `http_ping`,
gracefully falling back to `ceval`.)*

- `x/hirbench.py glue` (`hir direct` / `hir no hook` vs `ceval`): `attr_sum 0.21x/0.20x`,
  **`method_sum 0.15x/0.18x`** (was `0.18x/0.20x`), `filter_map 0.26x/0.26x`, `slots_dot 0.16x/0.20x`,
  **`bimorphic 0.13x/0.15x`** (was `0.14x/0.15x`), `dict_get 0.29x/0.29x`, `call_chain 0.05x/0.09x`.
- `x/hirbench.py glue2` (`hir direct` / `hir no hook` vs `ceval`): `make_objects 0.45x/0.46x`, `kw_calls 0.05x/0.06x`,
  **`fstrings 0.79x/0.87x`** (was `0.85x/0.89x`), **`dict_items 0.57x/0.55x`** (was `0.97x/0.85x`, **-41%**!),
  **`type_checks 0.13x/0.13x`** (was `0.17x/0.17x`, **-24%**!), `abc_checks 0.17x/0.04x`,
  **`gen_pipeline 0.75x/1.00x`** (was `0.82x/1.01x`), **`await_chain 0.98x/1.01x`** (was `0.99x/1.06x`),
  **`try_except 0.93x/0.95x`** (was `1.04x/1.07x`), `str_methods 0.65x/0.61x`,
  **`attr_update 0.39x/0.39x`** (was `0.73x/0.70x`, **-45%**!).

---

## 6. Next high-ROI targets for docs/98

1. **Compile-time warmup & `sympy` / `still_compiling` elimination:**
   - Pre-compile or fast-cache `paal/ll` stub MIR templates (avoiding repeated AST walking + slow QBE passes for the 231
     shared stubs) and only compile `fast_frameless_entry` once a function is actually called from a non-spliced site,
     eliminating `sympy`'s 180s timeout and `sqlglot_v2_optimize`'s `still_compiling` regression (`0.64x -> 0.92x`).
2. **Fix the 4 non-fatal compile-time refusals & wide-bitop selfaccel deopts:**
   - Fix `docutils` `KeyError: 3` (`HTMLTranslator.visit_comment`, `Line.state_correction`), `sphinx`
     `%__no_bytecode__` `QbeParseError`, and `http_ping` `IoPipeline._terminal_inbound` `QbeCheckError: unexpected None`.
   - Fix `reuse_slots.<locals>.access`, `ImmRole.matches`/`_wrapped`, and `arm64` `_rotate_right` wide-int deopts to
     push `amd64` QBE+ASM below `0.60x` and `arm64` below `0.64x`.
3. **Hidden-class unboxed fields, list strategies, generator escape analysis, & broader frameless ABI:**
   - Follow the Phase 1 architectural roadmap: unboxed `float`/`int` instance fields, homogeneous unboxed list strategies,
     single-consumer generator scalar replacement (`generators`, `coroutines`, `asyncio`), 2–4-way polymorphic inline
     caches (PICs), and extending `fast_frameless_entry` to `>4` args / defaults / `try`-`except`.
4. **GC-heap-size overhead (`create_gc_cycles`, `gc_traversal`, `btree_gc_only`):**
   - Drop or untrack `paal/ll` compiler AST/IR caches from CPython's cyclic GC so JIT metadata never inflates
     `_mi_heap_area_visit_blocks` GC scans.

---

## 7. Verification summary (HEAD `fb67d6d`)

- `make build` & `make check` (C++20 `-Wall -Wextra -Werror`, `flake8`, `ruff`, `mypy` across **612** source files):
  **0 issues**.
- Darwin cross-headers compile check (`g++ -std=c++20 -U__linux__ -Wall -Wextra -Werror -Wno-unused-parameter
  -fsyntax-only` across all 4 `paal/_rt/*.cc` files): **4/4 PASSED**.
- Standing invariants: `paal/_rt/` flat at **4 `.cc` files** (`codememory.cc`, `helpers.cc`, `plans.cc`, `rt.cc`);
  `paal/_rt/helpers.cc` at **2,132 lines / 29 `H(...)` entries**; `paal/rote` has **0** imports of `paal/hir`;
  `qbe`/`asm` text parsing/rendering (`via_text=True`) byte-identical on both `amd64` and `arm64`; `/tmp/paal-a64/tree`
  verified deleted.
- `.venv/bin/pytest -q --hir-refs 8 -n 32 paal/hir/tests paal/ll/tests`: **572 passed, 0 failed** (497.81s).
- `.venv/bin/pytest -q -n 32 paal/tests paal/cpy/tests paal/rote/tests paal/qbe/tests paal/asm/tests paal/mir/tests
  x/mircc`: **2,308 passed, 163 skipped, 0 failed** (252.15s).
- `.venv/bin/pytest -q --hookless -n 32 paal/tests`: **469 passed, 24 skipped, 0 failed** (124.03s).
- `.venv/bin/python -m paal.tools.soak --jobs 24`: **24/24 stdlib modules, 0 differing** (1 known `test_slots`, 2.0 min).
- `.venv/bin/python -m paal.tools.soak --hookless --jobs 24`: **24/24 stdlib modules, 0 differing** (2 known, 2.0 min).
- `PYTHONPATH=. .venv/bin/python x/selfcompile.py --arch both --jobs 16`: **6,680/6,687 compiled (99.9%), 7 refused,
  0 errors**.
- Real `qemu-aarch64` (`x/a64/build_rt.sh` + `x/a64/run.sh`): clean aarch64 `_rt` build, **365 passed, 1 skipped, 0
  failed** (2,362.82s) across `paal/ll/tests`, `paal/cpy/tests`, `paal/rote/tests`, `paal/mir/tests`, and 17
  `paal/hir/tests` modules (`test_attributes`, `test_escape`, `test_passes`, `test_refcounts`, `test_builtins`,
  `test_loops`, `test_storms`, `test_fused`, `test_basics`, `test_cross_arch`, `test_direct_entries`, `test_tiers`,
  `test_calls`, `test_records`, `test_strings`, `test_m11_lockfree_and_pure`, `test_m12_splicing_and_vec`).

---

## 8. Commits (`e36357c..fb67d6d` + this doc)

- `e36357c` `hir/qbe: deduplicate cold leaving/resuming stubs, fast hir_first compilation, and unblock inline_fast`
- `df77ed1` `Single-threaded lock-free fast paths, per-thread float/int freelists, and global-watch bloom filter`
- `95c39f9` `hir: frameless register-passing direct entries & lazy cold-path frame materialization`
- `dfcf2b3` `hir/ll/qbe: VirtualRecord escape analysis, dunder binop splicing, inline sqrtd, ASCII bitmasks, and slice/contains fast paths`
- `e4e6b49` `paal/ll: migrate 18 call, frame-push, attr, special, iter/send, periodic, and typecheck helpers out of _rt/helpers.cc (-1,080 lines, 47 -> 29 H())`
- `7a4066e` `hir: fix spliced inline_attr_sites pollution, UNARY_NEGATIVE big_ints support, and direct_big promotion`
- `fb67d6d` `hir: guard WeakrefNew in frameless lowering and restore spliced inline_attr_sites promotion`
