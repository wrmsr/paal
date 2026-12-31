# START HERE. READ THIS FIRST - INSTEAD OF THE DOCS BELOW IT.

**If you are an agent beginning a session on paal: this is the document to read, whole, before anything else.**
It compacts docs **00 through 146** (plus the pre-doc-100 structural cleanups: `paal/ll` -> `paal/llpy`, modular
`paal/_rt/`, `python -m paal` CLI, `paal/viz/` split) — the full dev log through December 2026 — into one place: what
paal is for, what it is compared with, how the code got to where it is, where it is going, and what was tried and
dropped and why.
Updated on 2026-12-31 at commit `d19e6116` (covering through `docs/146-qbe-and-aot-c-optimization-reviews.md`).

**Do not read docs 00-146 through.** They are kept as the historical record; look one up when this document cites it
and you need the detail (the index is section 8). Three things are *not* replaced by this document and are worth their
context:

- **Any latest dev docs not summarized in this document (currently anything numbered 147 and above).** They are newer
  than this compaction — **read them after this, in order**, before making changes so you do not miss recent work,
  invariants, or owner rulings.
- **`docs/73-hir-assessment-and-design.md`**, sections 4 to 9: the design of record for `paal/hir`. Read it before
  making deep architectural changes to `hir`.
- **Repository root**: `DEVELOPING.md` (how work is done in the container: builds, checks, the soak, measuring, arm64 —
  read it before running anything long), `CODESTYLE.md` (how code is written), `CAVEATS.md` (where paal may be told
  apart from the interpreter, by agreement), and `UPGRADING.md` (CPython patch-upgrade checklist and `# cpy:` audit).

Throughout, "the owner" is the person whose project and whose programs this is. Their rulings are quoted where the words
matter, with dates. They read the dev log, they run things on their own machines, and they have corrected the direction
more than once — section 7 is mostly the price of each correction.

Contents: 1 what paal is, in a page; 2 the point of it; 3 the rules that follow; 4 other systems; 5 how the code got
here; 6 where it stands and where it is going; 7 what was tried and dropped, and what it taught; 8 looking things up.


## 1. What paal is, in a page

`paal` is a near-pure-Python JIT compiler for **unmodified CPython functions**, for the **free-threaded** build of
exactly one pinned CPython release (**3.15.3t**). `paal.install()` (or `python -m paal ...`) compiles hot Python
functions on background threads of the same interpreter and runs them as native `amd64` or `arm64` code (Linux and
macOS/Darwin). Anything compiled code cannot continue with returns cleanly to the interpreter mid-function ("leaving",
"deopt") with frames reconstructed as the interpreter expects.

It is meant to do for **ordinary, well-factored, object-oriented Python** — "glue" / application code — what HotSpot
does for ordinary Java: accept a warm-up, profile, speculate on what the profile says, **inline deeply**, and then
eliminate what inlining exposes — calls, frames, attribute lookups, reference counting, and short-lived objects. It is
not a numeric/vector JIT and is not trying to be.

The compiler, SSA optimizer, low-level AST-to-MIR intrinsic compiler (`paal/llpy`), QBE backend (`paal/qbe`), assembler
(`paal/asm`), disk code cache (`paal/hir/vault`), and static HTML inspector (`paal/viz`) are all zero-dependency pure
Python. One compact C++20 extension, `paal/_rt`, holds what Python cannot do: entry hooks, executable code memory,
atomic ABI layout/plan queries, watchers, lazy frame reconstruction, and 29 remaining C helpers (`helpers.cc` down from
190 in docs/95).

Where it stands as of docs/99, against a **PGO+LTO** CPython 3.14.10t interpreter (which was the target back then) on
amd64 (Zen 2, settled, ratios `< 1.00x` mean faster than CPython):

| benchmark / suite | interpreter (`ceval`) | `hir direct` (default) | `hir no hook` | notes |
| --- | --- | --- | --- | --- |
| `real:http_ping` | 9.29 ms | **0.55x** (5.09 ms) | 0.60x | `hir` (non-direct): 5.04 ms |
| `real:marshal` | 4.79 ms | **0.35x** (1.66 ms) | 0.37x | 2.9x faster than `ceval` |
| `real:json_stream` | 6.17 ms | **0.49x** (3.00 ms) | 0.55x | 2.1x faster than `ceval` |
| `real:sql_render` | 5.03 ms | **0.39x** (1.98 ms) | 0.42x | 2.5x faster than `ceval` |
| `pyperformance` (all 121 in-proc) | 1.000x | **0.741x** (1.35x faster) | — | 99/99 manifest OK; 0 `hir_errors` |
| `pyperformance` (118, excl. 3 GC-heap) | 1.000x | **0.703x** (1.42x faster) | — | `asyncio` 0.863x (`coroutines` 0.07x), `math` 0.486x, `template` 0.882x |
| `glue2` highlights | 1.00x | `fstrings` **0.24x**, `dict_items` **0.18x**, `try_except` **0.20x**, `abc_checks` **0.04x** | | `glue` suite: 0.04x–0.29x |
| Self-accel QBE+ASM (offline, docs/98) | 1.000x | **0.642x** amd64 / **0.688x** arm64 | — | 0 byte mismatches; live self-accel still off |

(`x/hirbench.py real`, `x/pyperfbench.py`, docs/98–99.) The far goal remains, in the owner's words, "a mythical 5x–10x
speedup of `http_ping`" and V8/HotSpot-class general Python performance. Hardware profiling in docs/97 showed that
compiled code already spends only ~1% of cycles in `ceval`; the remaining gap is CPython C-API / allocator / GC /
`__tls_get_addr` traffic, eager physical frames on non-frameless calls and generators, and heap-object boxing.

Where it stands as of docs/112–121, on **CPython 3.15.3t** (ratios `< 1.00x` mean faster than `ceval`; PGO+LTO amd64
unless noted):

| benchmark / metric | interpreter (`ceval`) | `hir direct` (default) | notes & source |
| --- | --- | --- | --- |
| `bench_real` 4 core (`http_ping`..`sql_render`) | 1.000x | **0.488x** geomean | `marshal` 0.36x, `sql_render` 0.42x, `json_stream` 0.58x, `http_ping` 0.65x (docs/120, 3.15.3t PGO+LTO) |
| `bench_real` 18 default apps (excl. `astvm`) | 1.000x | **0.456x** geomean (2.19x) | `minitui` 0.25x, `goyaml` 0.32x, `btreemap` 0.36x, `sql_render` 0.39x, `marshal/jq/reflect` 0.41x (docs/112) |
| `pyperformance` (114 ex-gc/startup) | 1.000x | **0.659x** (1.52x) | 3.15.2t PGO+LTO (docs/102); 18-app subset improved another **-9.8%** (`0.911x` vs L6, `raytrace` 1.72x, docs/110, 112) |
| QBE+ASM self-accel (43 cases, 189.9k IL lines) | 18.874 s | **2.772 s** (6.81x) | `arm64` 3.199 s; 0.0 ms GC on settled reps; offline `selfcompile --arch both`: 16,292/16,300 (100%, 0 err, docs/112, 120) |
| Cold-code reduction (`O.coldmap` + `deopt_vm`) | — | **-32.4% to -47.1%** exec | -32.4% on 18 `real`, -47.1% on `self_accel_qbe`, -35.6% on `self_accel_hir`; `0.50x` geomean on `real` (docs/114) |
| Concurrent cycle GC (`paal.gc.collect()`) | 380.98 ms STW | **24.63 ms** STW (15.5x) | 3.92M-obj `paal_ast_corpus` (3.15.3t non-PGO); `left == 0` on all 16 workloads; strictly walled off in `paal/gc/` (docs/121) |

By docs/121, `paal/_rt` has grown cleanly into 18 `.cc` + 17 `.hh` modules (`arena`, `structs`, `deopt_vm`, `reclaim`,
`gc`, `words` added) while `helpers.cc` shrank further to **11 `RT_HELPER`** entries (**30** `get_helper_addrs` total)
and `paal/llpy` grew to **356** registered native stubs + ~190 `@mir_inline` templates with callsite `exact` static-type
specialization. The repository also gained CFG-wide partial escape analysis with virtual lists/dicts
(`paal/hir/passes/escape/pea/`), `pygen`-driven AOT dataclasses and 26 AOT HIR matchers (`make gen`), TSan and ASan MIR
passes, opt-in live self-acceleration (`self_accel=True`), interactive single-threaded sync debug mode
(`DebugConfig(sync=True)`), lifetime-segregated executable code pools + `MAP_JIT` + Design A zero-STW reclamation +
opt-in eviction (`docs/118`), modernized 3.15t `paal/utils/{reflect,inject,marshal}/`, a coverage-guided differential
JIT fuzzer (`paal/tests/fuzz/`), and walled-off concurrent cycle collection (`paal/gc/`, `paal/_rt/gc.cc`).

Where it stands as of docs/122–137, on **CPython 3.15.3t** (`memory_model='strict'` default, zero `ST_HEAD_ADDR`,
ratios `< 1.00x` mean faster than `ceval`; PGO+LTO amd64 Zen 2 unless noted):

| benchmark / metric | interpreter (`ceval`) | `hir direct` (default) | `hir no hook` | notes & source |
| --- | --- | --- | --- | --- |
| `bench_real` 18 default apps (`hirbench`) | 1.000x | **0.485x** (2.06x) | **0.522x** (1.91x) | 7-app hookless `-13.5%`, `btreemap` 0.27x, `goyaml` 0.32x, `jq` 0.41x, `http_ping` 0.58x (docs/131–132, 134) |
| `pyperformance` (119 ex-gc/startup) | 1.000x | **0.658x** / **0.648x** | 0.693x (base) | 60s / 180s settled after Wave 1 (`Exp 1–7c`); Waves 2–3 cut 42-bench set `-15.7%` (`0.475x -> 0.409x`: `scimark_sor` `0.0035x` under `strict`, `btree` `0.40x`, `meteor_contest`/`nqueens` `0.81x`, `sqlglot_v2_optimize` `0.91x`, docs/134) |
| `game` / `glue2` / `numeric` (`hirbench`) | 1.000x | **0.157x / 0.216x / 0.025x** | **0.172x / 0.222x / 0.026x** | `nbody` `-31.5%` under `strict`, `await_chain` `0.32x` direct / `0.35x` hookless (docs/132) |
| `x/sha256.py` (unmodified, 160 KB) | 393 ms | **62.2 ms (0.158x, 6.32x)** | — | `0` deopts; narrow `big_ints` + `IntMask` + parallel loop unpack (docs/125) |
| Portable wheel Vault prepack (`amd64`, v11) | 1.000x | **3.57x QBE / 3.40x stdlib** CPU | — | `2.46x / 2.55x` wall incl. install (`441` artifacts, `6.43 MiB` zstd `.pvpack`, `0` late compiles after user idle, Xeon VM, docs/135–136) |
| `paal/qbe`+`asm` (`bench_qbe` 43 cases, plain) | — | **-21.8% `amd64` / -26.2% `arm64`** | — | `19.65 -> 15.37 s` / `21.61 -> 15.94 s`; `arm64` `.text` `0.83x` of `amd64` (docs/124, 132) |
| Cold startup (`import paal; paal.install()`) | — | **47.3 ms** (`11` mods) | — | Down from `1,102.5 ms` (`511` mods, `23.3x`); `python_startup` `958 -> 53.9 ms` (`17.8x`, docs/123, 127) |

By docs/137, `paal/_rt` sits at 17 `.cc` + 16 `.hh` modules (`27.4k` L; `arena.{cc,hh}` retired to `x/`, `helpers.cc`
still at **11 `RT_HELPER`** / **30** `get_helper_addrs`, `rt_lock` migrated to detaching `PyMutex`, lock-free
`_co_instrumentation_version` monitoring, live mutable-global cells, fast `call_ex`/`call_kw_py`/`call_map_ctor`,
inline-values `VirtualRecord` in `deopt_vm.cc`, and folded Clang ASan+UBSan support), while `paal/llpy` grew to **387**
registered native stubs + **206** `@mir_inline` templates across 20 library modules. `paal/hir` (`204` IR ops, `26` AOT
matchers, `18` AOT `_dataclasses.py` packages across `paal/`, `97.2%` startup AOT hit rate) decomposed its god-contexts
into Guice-ready downward-only `Abstract` capability DAGs (`docs/133`, `136` GC-disabled weakref proofs), landed
default `memory_model='strict'` with `ObjectLock` hoisting (`docs/130`, `134`), zero-overhead caught exceptions, native
hookless generators, unboxed float/multi-return `[UB]` ABI (`L1-Part B`), expanded `<genexpr>` fusion, and redesigned
`paal/hir/vault` around v11 `.pvpack` LSM packfiles, 3-layer storage (portable wheel-bundled + `__pycache__/__paal__` +
opt-in shared), first-class `cpu_caps` (incl. ARMv8.1 LSE `casalb`), `ScalarConst` provenance, and programmatic hot-set
bundling + two-pass pre-settling (`docs/126`, `135`, `136`). Post-`137` (`6072c580..7dcb54bb`) also began landing
QBE `analyses.py`, direct MIR `Phi`s & lazy allocs, fused release slow paths, sparse coldmap register saving, and
realistic Django/FastAPI app benchmarks (`x/bench/apps/`).

Where it stands as of docs/138–146, on **CPython 3.15.3t** (PGO+LTO amd64 Zen 2 unless noted; `x.bench.apps` uses
modern portable Vault prepack + 3 `--reloc-worker` subprocesses on 4 pinned vCPUs):

| benchmark / metric | baseline | `paal` result | notes & source |
| --- | --- | --- | --- |
| `x.bench.apps paired`: `django:template` / `mixed` | `ceval` (`37.13` / `38.18 ms`) | **2.29x (`0.44x`) / 2.01x (`0.50x`)** | `16.02` / `18.79 ms` settled; `ready_s` `9.3 s` / `79.7 s` (docs/141, 145) |
| `x.bench.apps paired`: `fastapi:asgi` / `fastapi:http` | `ceval` (`2.96` / `619.2 ms`) | **1.40x (`0.72x`) / 1.36x (`0.74x`)** | `fastapi:asgi` cold `--reloc-worker` `16.29 s` idle / `115.9%` 30s work; restart `129.9%` (docs/139, 141, 145) |
| `x.bench.apps paired`: `django:portal` | `ceval` (`8.49 ms`) | **1.20x (`0.84x`)** | `7.11 ms` settled; restart `108.0%` 30s work (`4.29 s` idle, docs/139, 141, 145) |
| Thin Vault boot (`lazy_compiler=True`, `use_reloc_worker=True`) | `~1,290 ms` (`139.8k` GC objs, `116.9 MiB`) | **`261–274 ms` (`53.0k` objs, `56.9 MiB`)** | **0** heavy compiler modules loaded (`-331` mods), `-62.1%` GC objs, `-51.3%` RSS, `gc.collect()` **2.2–4.7x** faster (docs/141) |
| 1-vCPU multi-worker settling (`fastapi:asgi`, `w=3`) | `>45.75 s` stall (`58.97 s` `load_s`) | **`17.73 s` (`0.425 s` `load_s`)** | `12.17 s` prepacked (**100.1%** 30s work); `try_clean_batch` + prepacked `--reloc-worker` (`2.09x` faster RPC, docs/138) |
| Call-boundary & protocol kernels (plain `-O3` 3.15.3t) | plain / pre-change HIR | **2.1–433x** vs pre-change | `VirtualFunc` `120–144x`, `**kw` `VirtualTuple` `212–433x`, `<genexpr>`/`chain`/`next` `3.5–9.5x`, tuple-ABC `issubclass` `34.1x`, `BaseContext[k]` `3.00x`, `LazyObject` `s.DEBUG` `2.13x` (docs/140, 142) |
| `paal.tools.c` self-hosted CPython 3.15.3 / 3.15.3t | `GCC 13.3.0 -O3` (non-PGO/LTO) | **1.21x GIL / 1.19x FT** geomean | Down from `2.97x / 3.07x` (`startup` **0.95x / 0.98x**, `dict_120k` **0.95x / 0.98x**, FT `str_ops` **0.95x**; pure-C **1.13x / 1.09x**; 204/204 TUs + 22/22 sharedmods); `paal/_rt` IR-LTO `1.00x` on `glue` (docs/146) |
| `paal/qbe` (`bench_qbe` 43 cases) & `paal.gc.bench` | stock `ceval` / stock GC | **`14.181 s` / `14.5x` STW** | `726,207` code bytes; Slice 2–4A QBE wins (`list_walk` `2.75x`, `computed_goto_vm` `1.71x`, `known_bits_guards` `1.63x`); `paal_ast_corpus` `32.39 ms` (`0` left, docs/145, 146) |

By docs/146 (at `d19e6116`), `paal/_rt` has been converted completely from C++20 to **GNU C11 (`-std=gnu11`)** (`22 .c`
+ `19 .h`, `33.0k` L, zero `libstdc++`/`libgcc_s` deps, sole dynamic export `PyInit__rt`, GNU `__attribute__((cleanup))`
RAII, C11 `_Generic`/`_Static_assert` + `paal/tools/rt/gen.py` `_registry.c` codegen, intrusive-treap `codememory.c`,
5-file `gc*.c` split, still **11 `RT_HELPER`** in `helpers.c` / **30** `get_helper_addrs`). `paal/workers/` unified
runtime threads, hardened subprocess RPC workers, checkout pools, and `os.register_at_fork` quiescing (`PaalForkHook`).
`paal/llpy` grew to **398** registered native stubs + **215** `@mir_inline` templates, and `paal/hir` (`208` IR ops,
`26` AOT matchers, `21` AOT `_dataclasses.py` packages across `paal/`) added thin `lazy_compiler` Vault loading
(`qbe/lite`, `asm/lite`, `self_accel='prepack'` default in stamped wheel releases), quiet `OP_XCLOSE` deallocs,
24-param `CallBound` coroutines, `slot_tp_getattr_hook` / `ObjectGetAttr` / `GetAttrDefault`, `VirtualFunc`,
multi-stage `<genexpr>` fusion, unified frameless `CallGetter` protocol dispatch, and plain `dict`-subclass
`GuardVersionSet`. Alongside the JIT, `paal/tools/c/` matured into a pure-Python C11+GNU compiler + ELF64/Mach-O linker
(with IR-level LTO) over newly reorganized `paal/qbe/` and `paal/asm/` subpackages (`arch/{amd64,arm64,rv64}`, `ir/`,
`opt/`, `regalloc/`, `emit/`, `lite/`), while 6h + 9h stress/ASan+UBSan/`-UNDEBUG`/OOM/fuzz sessions (`docs/143`, `145`)
uncovered and fixed 15 real soundness bugs.

There are **two engines** in the tree (the old `paal/baseline` engine was deleted in docs/91):

- **`hir`** (`paal/hir`, **the default**, with `direct_entries=True` by default since docs/89): typed SSA graph with
  frame states, 11-step optimization pipeline (constant folding, CFG simplification, refcount optimization, guard
  elimination, load forwarding, escape analysis, loop invariant hoisting), deep non-pure inlining with lazy callee
  frames, frameless register-passing direct entries, polymorphic inline caches, zero-alloc sync coroutines, its own
  first tier and centralized profiling (`paal/hir/profiling/`), optional `hookless=True` mode, and an opt-in persistent
  disk code cache (`paal/hir/vault/`, off by default). **All new optimization work goes here.**
- **`rote`** (`paal/rote`): CPython's specializing interpreter unrolled directly from live inline caches. Strictly
  independent of `paal/hir` (0 imports either way, enforced by tests). Kept as a reference and measuring instrument.


## 2. The point of it

This is the section to have in mind when deciding what to work on. Most wasted weeks in the log (section 7) were weeks
spent on something this section rules out.

### 2.1 The code it is for

The owner's code, and code like it: large, long-lived, **multithreaded server processes** written in a data-oriented,
Java-like style. Their words (2026-11-12): "our eventual goal workloads are jvm-like large multithreaded processes, so
large heaps will be normal." Concretely, as the real programs show it:

- **Many small functions and methods that mostly call other small functions.** One request of the HTTP server is 953
  calls in 458 us (docs/53); it executes about 7,400 *distinct* bytecode instructions, most of them two or three times
  (docs/70). There is no hot loop. The profile is flat.
- **Tiny records**: frozen (and non-frozen) dataclasses, NamedTuples, enum members as class-level defaults
  (`_state: State = State.NEW`), made and dropped constantly.
- **Checks everywhere**: `check.not_none(x)`, `check.state(...)`, `check.isinstance(...)` — where `check` is an
  *instance* bound by an import, so each is an attribute read, a bound method, and a call of a two-line body.
- **Properties, `super()`, classmethods, abstract base classes** (`isinstance(x, SomeABC)`), weak references
  (`self.__ref()`), lazily computed attributes (`try: return self._lower` / `except AttributeError: ...`), exceptions
  used as control flow (25 raise-and-catches a request).
- **Call sites that settle**: after warm-up nearly every site sees one receiver type or callee, a few see two to four,
  a few (dispatch tables, visitors, handlers) see many. Mono-, bi-, polymorphic, megamorphic — the JVM's taxonomy.
- **asyncio.** Much of the owner's real work runs under it: coroutines awaiting coroutines, `async with`, async
  generators, queues. Zero-alloc direct sync `await` and pure `_asyncio` getsets pushed `pyperformance`'s `asyncio` tag
  to `0.863x` (and `coroutines` to `0.07x`, docs/99), while async suspension/event-loop workloads still have headroom.

What makes such code slow in CPython is not arithmetic. It is the *abstraction*: frames made and torn down, guarded
attribute lookups, boxed objects with reference-count writes on every use, C-API calls paying `__tls_get_addr`, and
heap-allocated small records and iterators. None of it is essential once a profile tells you which function a call
reaches and which class an object is.

### 2.2 HotSpot's shape

The model is the JVM's, stated by the owner: "hotspot-style big glue code optimizer, numeric performance nice to have
but absolutely not the point, heavy inlining, freethreaded only, aggressively pure python / minimal c++ rt".

- **Warm-up is accepted.** The compiler is Python and runs on background threads. What is judged is steady state after
  specialization settles. (Warm-up is still *reported* alongside steady-state numbers, and compile throughput / GC-heap
  churn during warm-up has repeatedly mattered on large workloads like `sympy`, `sqlglot`, and `fastapi_http`.)
- **Profile, speculate, deopt.** Every optimization is a guarded bet on what was seen, with exact interpreter fallback
  at that instruction. Code that keeps leaving at one site ("a storm") triggers instant zero-probe PIC expansion from
  per-compile cold `miss_store` recordings (docs/98), or recompilation with that instruction despecialized.
- **Inlining is the optimization the others stand on.** HotSpot's lesson: remove *the call, the frame, the allocation,
  the memory traffic*, in that order. Inlining in `hir` is CFG/loop graph splicing with lazy callee frames (docs/88–90)
  — no purity wall — followed by passes over the combined graph.
- **Then scalar replacement.** The owner's answers to docs/46 (2026-11-09, recorded in docs/48) stand: allocation is not
  observable; non-escaping non-frozen dataclasses count too; do not refuse classes merely because they support weakrefs;
  `__post_init__` that only reads fields is inlined; `dataclasses.replace` as an intrinsic is worthwhile. `hir`'s
  `EscapeAnalysis` pass now implements `VirtualRecord` (incl. nested, loop-local, mutable snapshot, and `AllocInstance`),
  `VirtualTuple`, `VirtualEmptyDict`, `VirtualSeqIter`, `VirtualEnumIter`, `VirtualRangeIter`, `VirtualTupleIter`,
  `VirtualDictIter`, and `VirtualListSlice` (docs/93, 95, 97–99). In docs/110 and docs/112, `escape.py` was replaced by
  a unified CFG-wide partial escape analysis (`paal/hir/passes/escape/pea/`) supporting cold-branch edge sinking,
  optimistic loop-header speculation, nullable virtual merges, and virtual mutable containers (`ListDesc`/`VirtualList`
  and `DictDesc`/`VirtualDict`), verified by a 54-test Optimization Garden (`paal/hir/tests/garden/`).

### 2.3 Numeric performance is not the point

Numeric inner loops "already run in C, C++, Fortran or Rust" (docs/37). `paal` keeps 59-bit unboxed `int` and `float`
arithmetic (and `array.array` / `sqrtd` fast paths) because real programs contain them and SSA gets them cheaply — and
`numeric` / `game` / `scimark` are regression checks. **A result on a numeric loop or microbenchmark is not progress by
itself.**

The yardsticks are **`bench real`** (`./python x/hirbench.py real`), the upstream **`pyperformance`** suite
(`paal/tools/bench_pyperf.py` / `x/pyperfbench.py`, 99 manifest benchmarks), and offline **QBE+ASM self-acceleration**,
all against a **PGO+LTO** interpreter, paired with footprint / cache-line checks (`x/hirfoot.py`, `x/hirlines.py`).

### 2.4 Free-threaded only

Not a constraint that was accepted: the premise. A compiler written in Python running beside the program is only
tolerable when its threads do not take a lock the program needs (docs/00), and target programs are multithreaded. The
GIL build is permanently out of scope; there is no dual-mode code.

What follows for generated code and the runtime, each learned at least once the hard way:

- A value read out of a shared object must be **owned** before use (`_Py_TryIncrefCompare`-style: take a reference,
  re-read, compare). Deferred ("tagged") references are safe only on a frame's visible stack or for objects the
  compiled code itself pins. A `NULL` stack reference is not zero bits (and changes to `1` in 3.15 — see docs/100).
- Reference counts are biased (this thread's count is a plain store; another thread's is atomic or queued). The inline
  expansion is: immortal? nothing. This thread's? plain store. Otherwise cold call. Order and fall-through layout are
  measurable (6.5% on `http_ping`, docs/81). Single-threaded lock-free paths gate on `paal_st_head == tstate` and
  automatically deactivate the moment a second thread spawns (docs/97).
- **Code that has settled writes nothing shared.** A per-call counter in compiled code cost 12x at 24 threads (docs/66).
  No always-on shared counters, no global lock on entry (lock-free since docs/38).
- **No stop-the-world from the compiler, and no heap scans** (docs/63; the owner: "we need to not do heap scans if at
  all possible"). Running code hands the compiler what it needs at a cold moment. Approved exceptions: the hookless
  mode's batched `vectorcall` swap (one STW for all waiting functions), and watcher callbacks.
- Compiled code is never freed while a session lives (another thread may be in it). There are no safe points.
- The collector and `sys._current_frames` stop the world, see every frame, and may run at any allocation: whatever is
  on a frame must be valid then.
- Compiler threads block all asynchronous signals (`_block_async_signals()`, incl. `paal-pool`), and isolate scratch
  allocations via `paal/pool.py` so compile churn doesn't bloat CPython's cyclic GC heap (docs/99).
- **Aggressively free-threaded only (zero new `ST_HEAD_ADDR` crutches, docs/102, 105, 107, 110):** Since docs/102, new
  container and attribute fast paths use lock-free QSBR reads, thread-unique unlocked checks, and `mutex_trylock` /
  `PyCriticalSection` fallbacks rather than single-threaded global switches. Both **TSan** (`paal/mir/tsan.py`,
  docs/107) and **ASan** (`paal/mir/asan.py` + redzoned QSBR-safe `Arena`, docs/110) instrument JIT-generated MIR with
  zero overhead on non-sanitizer builds. Scratch-thread mimalloc segment pinning is strictly prevented via
  `paal/clean.py` (`ScratchRunner`), `paal/bytecode/codeattrs.py`, and non-GC C++ `RawWords`/`ProfileStore`
  (`paal/_rt/words.cc`, docs/105, 108).
- **Zero `ST_HEAD_ADDR`, default `memory_model='strict'`, detaching `rt_lock`, & folded UBSan (docs/127, 128-ubsan,
  130, 134):** `ST_HEAD_ADDR` was deleted completely from `_rt`, `llpy`, and lowering (`docs/127`); default
  `memory_model='strict'` enforces cross-object linearizability via `OpTraits.HEAP_FREE` while `ObjectLock` (`ob_mutex`
  try-lock + `managed_dict == NULL`) restores `strict`-sound loop hoisting (`docs/130`, `134`); `UnpackList` uses QSBR
  lock-free reads (`docs/132`); `rt_lock` uses detaching `PyMutex` so contended waiters never block STW (`docs/127`);
  and **UBSan** (`-fsanitize=undefined -DPAAL_UBSAN=1`, `_Py_NO_SANITIZE_FUNCTION` on C++->JIT indirect calls) is folded
  into the Clang ASan+UBSan+assertions build (`docs/128-ubsan`).
- **C11 `_rt` atomics, `func_watcher` inflight guard, OOM-proof `_StopSignal`, & fork quiescing (docs/138, 143, 144,
  145):** `paal/_rt` uses C11 `<stdatomic.h>` + POSIX `pthread_key_create` TLS destructors; `watches.c` guards
  `deps_watch_func` against CPython's `handle_func_event`-before-STW window via a 16-slot `FuncInflightMod` ring;
  `calls.c:call_map_ctor` buffers mapped values off-container before atomic list/tuple construction (preventing
  exposed-`NULL` / unlocked-resize races against `gc.get_objects()`); `JitRuntime._stop_event` uses an allocation-free
  `_StopSignal` (OOM-proof); and `PaalForkHook` cooperatively cancels compiles, OS-joins runtime threads, and waits for
  Linux `/proc/self/task/<tid>` reaping (`wait_os_thread_reaped`) before `os.fork()`.

### 2.5 One CPython, pinned

`paal` supports **exactly one patch release** of the free-threaded build (**3.15.3t**), checked at build
(`paal/_rt/python.hh`), at import, by generators, and by `paal/tests/test_pin.py`. It reads CPython's private structs,
calls unexported symbols by address, and reads layouts dynamically from `_rt` (`get_object_layout()` /
`get_ll_layout()`), never hard-coded in Python. A bump is a deliberate event (`ref/cpython`, `paal/pyops/csrc/`,
regenerated `paal/opinfo`, pins, dev-log doc); no multi-version shims.

### 2.6 Python, aggressively; a minimal C++ runtime

The compiler is Python because the project's wager is that a compiler people can change in an afternoon beats one that
compiles fast (docs/00: "make compiler development feel like Python development"). The owner's rulings sharpened that:

- **The only native code is `paal/_rt`** (2026-11-10). C-style C++20, modularized across 12 `.cc` and 13 `.hh` files
  (~11.6k lines total): module lifecycle, `co_extra` state, eval-frame & hookless entry, direct call dispatch, lazy
  callee/frameless deopt frames, per-thread virtual scratch pool, ABI layout tables, site planners, watchers,
  weak-referenced noted types, huge-page `CodeMemory`, and 29 remaining C helpers in `helpers.cc` (1,041 lines — shrunk
  from 8,028 lines / 190 `H(...)` in docs/95!). **No other compiled dependency**: no LLVM, no C QBE, no external
  assembler. `paal` has zero runtime dependencies.
- **Low-level runtime helpers live in pure Python (`paal/llpy/`, docs/96–98)**: an in-house typed-Python AST-to-MIR
  compiler producing **269** immortal native stubs in `CodeMemory` AND direct `@mir_inline` MIR templates inside HIR
  lowering (using native MIR/QBE atomics `ldarl`, `stlrl`, `casb`). New fast-path helpers belong in `paal/llpy/`, not
  `paal/_rt/helpers.cc`.
- **The back end is ours and is Python**: `paal/qbe` (ported from QBE, then diverged into idiomatic Python — 3.6x+
  faster compiles, de-textified in docs/91, major amd64/arm64 code-quality passes in docs/85 and post-99) and
  `paal/asm` (`amd64`/`arm64` assembler/disassembler). The normal path passes structured records directly in-process
  (never importing text parsers), while preserving byte-identical IL/asm text rendering and parsing (`via_text=True`)
  for diagnostics, golden tests, and subprocess workers.
- **Self-application is an aspiration.** `paal` compiling `paal` is where compile time stops being a cost. Offline
  self-acceleration already runs `paal/qbe` + `paal/asm` at **0.642x** (`amd64`, 1.56x faster) / **0.688x** (`arm64`)
  and full HIR->ASM at **0.701x** with 0 byte mismatches (docs/98). **Live runtime self-acceleration remains disabled**
  until cold-start + `paal/hir/vault` integration beats CPython end-to-end.
- **The compiler shares the interpreter with the program, openly.** Never add an import hook, `sys.meta_path` entry,
  private builtins, or isolation of compiler from program (docs/75, removed same day on the owner's order).
- **Post-docs/99 runtime & pure-Python evolution (docs/104, 108, 111, 114, 118, 121):**
  - `paal/_rt` expanded selectively to 18 `.cc` + 17 `.hh` (~27.2k lines) for strictly native concerns: `no_gc`/POD
    `PaalStructMeta` (`structs.cc`), 512 MiB 64 KiB-slab VA-cage `Arena` (`arena.cc`), non-GC `RawWords`/`ProfileStore`
    (`words.cc`), compact C++ Deopt Mini-VM (`deopt_vm.cc`), Design A zero-STW code reclamation & eviction
    (`reclaim.cc`), and single-file concurrent cycle collection (`gc.cc`) — while `helpers.cc` shrank further to **11
    `RT_HELPER`**s (**30** `get_helper_addrs` total, budget `<= 30`).
  - `paal/llpy/` grew to **356** registered immortal native stubs + ~190 `@mir_inline` templates supporting callsite
    `exact={'param': StaticImmutableType}` specialization (`docs/104`) and mandatory `# cpy: <file>:<symbol>` audit
    annotations (`docs/108`).
  - **Live runtime self-acceleration** landed as opt-in `paal.install(..., self_accel=True)` /
    `python -m paal --self-accel` (still **off by default**, docs/111), running QBE+ASM in-process on FT `ScratchRunner`
    threads with strict user-first scheduling and a 4 KB bytecode cap (`DEFAULT_SELF_MAX_BYTECODE = 4096`).
  - **AOT Python codegen (`paal/utils/pygen/`, docs/114, 116, 119):** `make gen` generates idempotent
    `# @paal-generated` AOT dataclass installers (12 packages) and 26 HIR pattern matchers (`_matchers_*.py`) with zero
    runtime build step (transparent JIT fallback).
  - **Walled-off concurrent cycle GC (`paal/gc/` + `paal/_rt/gc.cc`, docs/121):** Strictly C-extension only (zero
    CPython patches, zero hidden `libpython` symbols, never imported eagerly by `paal`).
- **Post-docs/121 runtime, capability DAGs, lazy startup, & portable Vault (docs/122–137):**
  - `paal/_rt` retired `arena.{cc,hh}` to `x/` (now 17 `.cc` + 16 `.hh`, `27.4k` L), keeping `helpers.cc` at **11
    `RT_HELPER`** / **30** `get_helper_addrs` (`<= 30`), while `paal/llpy/` grew to **387** registered stubs + **206**
    `@mir_inline` templates across 20 library modules.
  - `paal` cold import & `install()` became lazy via PEP 810 `lazy` imports, static `EngineCapabilities`, and `97.2%`
    AOT-generated dataclasses across 18 packages (`47.3 ms`, `11` modules vs `1,102.5 ms` / `511` modules, `docs/123`),
    with `paal.utils.dataclasses` adding compact $O(1)$ reprs (`repr_fn='or_none'|'short'`, `docs/122`), infix `|` +
    mypy plugin (`docs/123`), and `dc.Packed` (`docs/127`).
  - `paal/hir` decomposed its god-contexts into Guice-ready downward-only `Abstract` capability DAGs (`docs/133`), and
    `paal/hir/vault` evolved into a 3-layer v11 `.pvpack` LSM store supporting portable wheel-bundled baseline compiler
    packs (`paal/hir/vault/bundle.py`, `docs/126`, `135`, `136`).
- **Post-docs/137 C11 `_rt`, `paal/workers`, thin Vault, & pure-Python AOT C (`paal/tools/c`) (docs/138–146):**
  - `paal/_rt` converted completely from C++20 to GNU C11 (`-std=gnu11`, zero `libstdc++`/`libgcc_s`, sole export
    `PyInit__rt`, `22 .c` + `19 .h`, `33.0k` L incl. 5-file `gc*.c` split & `_registry.c` codegen via
    `paal/tools/rt/gen.py`), keeping `helpers.c` at **11 `RT_HELPER`** / **30** `get_helper_addrs` (`<= 30`), while
    `paal/llpy/` reached **398** registered stubs + **215** `@mir_inline` templates.
  - Installed wheel releases (`paal.__about__.__revision__` stamped) default to `self_accel='prepack'` + frozen
    read-only bundled Vault + `use_reloc_worker=True` + `lazy_compiler=True` (zero heavy compiler modules loaded in the
    app process until a cold miss, `-62%` GC objects, `-51%` RSS; unstamped dev checkouts keep `self_accel='off'`,
    `vault=None`).
  - `paal/workers/` unified runtime threads, hardened subprocess RPC workers, checkout pools, and `os.register_at_fork`
    quiescing (`PaalForkHook`); `paal/qbe` and `paal/asm` decomposed into clean `arch/` + `ir/`/`opt/`/`regalloc/`/
    `emit/`/`lite/` subpackages; and `paal/tools/c/` matured into a pure-Python C11+GNU compiler + ELF64/Mach-O linker
    (with IR LTO) capable of building and linking CPython 3.15.3/3.15.3t and `paal/_rt` itself.

### 2.7 What "correct" means here

- **Sound, in the low-level sense, always**: no crash, no wrong value, no leaked or double-dropped reference on a
  well-behaved program. The owner (2026-11-09): "crashing or breaking refcounts is never acceptable", whatever the
  performance benefit. A rare crash is never something to live with.
- **Faithful by default**: results, exceptions and their messages, tracebacks and line numbers, `locals()`, writes
  through `frame.f_locals`, `sys.monitoring`, pdb, signal handlers at the same instruction boundaries — as the
  interpreter. Checked by running CPython's own test suite under each engine (`paal.tools.soak`) and `--hir-refs 8`.
- **Agreed slack**, recorded in `CAVEATS.md`: objects may be freed slightly later; allocation is not observable; an
  `AttributeError`/`KeyError` nothing could see is not made; identity of deferred float copies; a few more. A new
  observable difference is the owner's decision and goes in `CAVEATS.md`.
- **Not hardened against misbehaving programs.** The owner (2026-11-18): "we seek to accelerate well behaved python
  written by adults, patching `len` is not that ... I absolutely do not care to try and cover every little base there."
  When a failure traces to monkey-patching builtins or lying via `__class__`: document why, skip the test, move on.

### 2.8 What time is for

Standing priorities (2026-11-18):

1. Performance of generated code on glue and real application workloads.
2. Hygiene and scalability of the code generator so it can maintainably take more optimizations.
3. Low-level correctness as in 2.7.

Not: robustness against abuse, documentation polish for outsiders, numeric loops for their own sake, or older/smaller
CPUs. Target hardware is the owner's **Threadripper 3960X (Zen 2, amd64 Linux)** — where front-end I-cache lines and
taken branches cost — and **Apple M4 Max (arm64 macOS)** — where instruction count costs. Neither is this container.


## 3. The rules that follow

A checklist to verify every plan against. Each has a concrete reason above or in section 7.

| rule | since |
| --- | --- |
| Free-threaded CPython only; one pinned release (`paal/_rt/python.hh`, `test_pin.py`); internals used freely | docs/00, 35 |
| The only native code is `paal/_rt`; zero runtime deps; `paal/qbe` + `paal/asm` are the back end; new fast-path helpers go in pure-Python `paal/llpy/`, shrinking `_rt/helpers.cc` (currently 29 `H(...)`) | docs/91, 96–97 |
| Targets: Zen 2+ (`amd64` Linux) and M4+ (`arm64` macOS & Linux). Every change must assemble for both (`test_cross_arch.py`), pass Darwin `-U__linux__ -Wall -Wextra -Werror` on `_rt/*.cc`, keep `x18` untouched, and avoid amd64-only tricks; milestones verify on real `qemu-aarch64` (`x/a64/`) | docs/30, 85, 91 |
| **`paal/rote` and `paal/hir` are strictly mutually independent** (0 imports either way, enforced by `test_independence.py`). **`paal/hir/vault` and `paal/viz` are strictly opt-in** (zero eager imports from `paal`). Live runtime self-acceleration stays disabled unless explicitly turned on | docs/83, 91, 98 |
| **`qbe`/`asm` text parsing and rendering stay byte-identical (`via_text=True`) on both `amd64` and `arm64`**, while normal in-process compilation never imports either text parser | docs/91, 96 |
| **Inlined calls get no real frames on the hot path.** Lazy callee frames (`paal_hir_push_callee` / `own_pushed` / `finish_pushed`) or frameless deopt reconstruction (`paal_hir_frameless_push_deopt` / `finish`) build real frames only on cold exits or un-inlined call-outs | docs/73, 88, 97 |
| **Heap-neutral optimizations**: do not alter live CPython heap object layouts or mutate heap boxes in place without explicit owner approval; prefer register/virtual/stack-allocated representations | docs/97, 99 |
| No import hooks, no compiler isolation; no hardening against misbehaving programs (skip the test) | docs/75, 77 |
| No heap scans, no walks of all classes/functions, no STW on compile paths (exceptions: hookless batched `vectorcall` swap, watchers; tools exempt). Settled code writes nothing shared | docs/63, 66 |
| Environment variables never change JIT behavior — only diagnostics (`PAAL_DIAG`, `PAAL_DUMP`, `PAAL_COMMENTS`) and test-harness multipliers (`A64_PATIENCE`, `PAAL_TEST_SKIP_*`) | docs/45, 91, 99 |
| **Judge codegen by wall time on an idle machine AND executed 64B cache lines (`hirfoot`/`hirlines`)**, not instruction count alone. Beware cold C-call diamonds on hot straight-line ops (they wreck QBE register allocation) | docs/80–81, 95 |
| Quote only numbers an in-repo command reproduces, naming the command, machine, and interpreter build (**PGO+LTO**). Measure real workloads (`x/hirbench.py`, `x/pyperfbench.py`), never trust microbenchmarks alone | docs/59, 68, 94 |
| Gate every commit on `make fix` + `make check` (`flake8`, `ruff`, `mypy`, exit status checked directly). Soak (`paal.tools.soak`) and `--hir-refs 8` on lowering/lifting/inlining/runtime changes | docs/62, 87 |
| Commit to `master` as you go; no branches; one-offs in `x/`; dev-log doc per work block; `CODESTYLE.md` + records (`dataclass`/`NamedTuple`) over 3+ tuples | docs/70, 87 |
| Decisions changing observable behavior (`CAVEATS.md`), defaults, or major ABI boundaries are the owner's: discuss first when the owner is at the keyboard | throughout |
| **Aggressively free-threaded only**: zero new `ST_HEAD_ADDR` single-threaded dual-mode crutches; use FT lock-free QSBR reads, unique-owner checks, and `mutex_trylock` / `PyCriticalSection` fallbacks | docs/102, 105 |
| **`paal/qbe/` stays 100% HIR-unaware and upstream QBE-compatible** (zero diffs in upstream `golden/{asm,stages}/`); generic features like `O.retaddr` and `O.coldmap` belong at the QBE/MIR boundary | docs/107, 114 |
| **`paal/gc/` is strictly walled off**: zero eager imports from `paal`, all native code in single-file `paal/_rt/gc.cc`, zero hidden `libpython` symbols, zero `RT_HELPER` additions, zero permanent `ob_ref_shared` pollution | docs/121 |
| **`paal-scratch` clean-heap discipline (`test_clean.py`)**: pre-warm caches on clean thread (never lazily mutate tables on scratch), read code attrs via `paal/bytecode/codeattrs.py` (never `code.co_varnames`), use `RawWords.adopt_clean()`, skip `PyWeakref_NewRef` under `paal_rt_tls_self` | docs/105, 108, 111, 113–114 |
| **AOT codegen (`make gen` / `make fgc`)**: use `paal/utils/pygen/` with `# @paal-generated` markers, 100% `[unchanged]` idempotency, per-class `PyCodeObject` cloning (`clone_attr_code`), and canonical primitives before mutable-dict hints in Vault | docs/114, 115, 116 |
| **Acyclic compiler DAGs & 4 KB self-accel cap**: downward-only shared context objects (`_LowerContext`, `LiftContext`, `PeaContext`) with zero `dispose()` cycle-breaking hacks (verified with GC disabled in `test_lifetime.py`); keep hot compiler passes below `DEFAULT_SELF_MAX_BYTECODE = 4096` | docs/113, 116–117, 120 |
| **Sanitizers & `# cpy:` discipline**: keep `paal/llpy/lib/*.py` annotated with `# cpy:` (`test_llpy_lib_cpy_annotations`), never pass `obj + off` to `mutex_trylock`/`mutex_unlock`, keep `RT_HELPER`/`get_helper_addrs <= 30`, and run TSan/ASan from isolated `.venv-{tsan,asan}` + `/tmp/paal-{tsan,asan}-run` overlays | docs/107, 108, 110 |
| **Code reclamation & sync debug modes**: Stage 2 background reaping (`reclaim_code=False`) and Stage 3 eviction (`max_code_bytes=0`) stay OFF by default (`CodeReclaimConfig`), and `CodeReclaimConfig` is mutually exclusive with `DebugConfig(sync=True)` | docs/118, 120 |
| **Zero `ST_HEAD_ADDR` & default `memory_model='strict'`**: `ST_HEAD_ADDR` is deleted permanently; cross-object linearizability is enforced by default (`OpTraits.HEAP_FREE` allowlist; `'relaxed'` opt-in); `strict`-sound loop hoisting uses non-blocking `ObjectLock` (`ob_mutex` try-lock + `managed_dict == NULL`) | docs/127, 130, 134 |
| **Detaching locks, FT 3.15t invariants, & Clang UBSan**: `rt_lock` is a detaching `PyMutex` (never hold non-detaching locks across `Py_BEGIN_CRITICAL_SECTION`/`Py_CLEAR`/STW); wrap `co_tlbc` reads in `Py_BEGIN_CRITICAL_SECTION(co)`; defer exact `PySet_Type` in `paal/gc` (PEP 649 unlocked `SET_ADD`); annotate C++->JIT & type-erased indirect calls with `_Py_NO_SANITIZE_FUNCTION`; never pass `nullptr` to `memcpy`/`memcmp` even for `len == 0` | docs/127, 128-ubsan |
| **Architecture obliviousness above QBE & `cpu_caps`**: Zero `amd64`/`arm64` conditionals in `paal/hir`, `paal/rote`, or `paal/mir`; thread opaque 64-bit `cpu_caps` through `Target` into QBE/Vault only (`baseline_cpu_caps`: ARMv8.0 on `linux/arm64`, LSE on `darwin/arm64`, `0` on `amd64`) | docs/134, 135 |
| **Self-accel-first compiler representation**: Keep `paal/qbe` hot loops on unboxed `array.array` / `SparseBitIntSet` (boxed `PyInt`/`set[int]` regressed Tier-2 self-accel +48%); benchmark compiler changes both plain and self-accelerated, and honor `tls_self_no_enqueue` / preloaded-compiler queue discipline (`adaptive_self=False` default) | docs/134, 136, 137 |
| **HIR capability DAGs, lazy startup, & iterative QBE**: Keep lifting/lowering/PEA collaborators downward-only over narrow `Abstract` capabilities (136 GC-disabled weakrefs, zero `dispose()` hacks); keep `import paal`/`install()` lazy (`paal.autoload` skips subinterpreters); keep QBE passes iterative under `recursionlimit=1000` | docs/123, 128-ext, 133 |
| **Vault portability, provenance, & non-interference**: Track `ScalarConst` provenance before address matching; record & validate all class-level MRO assumptions (`ClassAttrCheck`); use raw `os.open`/`os.read`/`os.write` (never `builtins.open`) on background Vault paths; snapshot live dicts/mappingproxies (`dict.copy()`) and use atomic `.get(..., _MISSING)` | docs/126, 127, 135, 136 |
| **Cleanroom external fuzzing & compact IR reprs**: External GPL fuzzers (`fusil`, `lafleur`) stay strictly black-box outside the repo; IR/graph/container dataclasses use `repr_fn='short'`/`'or_none'` so `repr()` stays $O(1)$ and never invokes user `__repr__` | docs/122, 128-ext |
| **C11 `_rt` discipline (`-std=gnu11`)**: zero C++ / `libstdc++` / `libgcc_s` deps; `-fvisibility=hidden` with sole export `PyInit__rt`; RAII via `paal/_rt/raii.h` cleanup attributes; register methods/helpers via `RT_METHOD`/`RT_HELPER` + `make gen-rt-registry` (keep `get_helper_addrs <= 30`); zero-init stack structs (`= {0}`); verify zero warnings under both GCC and Clang with `-Wvla -Werror` and `-U__linux__` | docs/144, 145 |
| **Clean-heap Vault & thin `lazy_compiler` discipline**: batch consecutive Vault hits on `paal-clean` (never bounce through `ScratchRunner` or spawn unused subprocesses); isolate parallel `preload_modules` workers via `enter_scratch_thread()`/`exit_scratch_thread()`, call `deps.finalize()` & `site_words.detach()`, keep Vault schema dataclasses `no_gc=True`, and keep `paal/{qbe,asm}/lite` and Vault load-path imports free of heavy compiler modules | docs/138, 139, 141 |
| **Protocol & `__getattr__` specialization invariants**: `slot_tp_getattr_hook` specialization requires verifying `tp->tp_getattr == NULL` and `__getattribute__ is object.__getattribute__` inside the type-version bracket (and `LoadField.landing = None`); `ATTR_ABSENT` requires strict `PyObject_GenericGetAttr`; frameless `CallGetter` custom-Python post-processing (`__bool__`/`__index__`/`__del__`) must sync/materialize the caller frame via `HIR_FINISH_POST_LEAF` | docs/139, 141, 142, 143 |
| **Worker lifecycle, OOM safety, & fork quiescing**: use allocation-free `_StopSignal` and never hold non-detaching locks across `Py_DECREF`/allocations; defer in-flight subprocess FD teardown to `call()`'s `finally`; quiesce & wait for Linux `/proc/self/task/<tid>` reap before `os.fork()`; never call unlocked `_PyList_AppendTakeRef` or expose `NULL` slots in GC-tracked containers across Python callbacks | docs/143, 145 |
| **QBE correctness & `jmptab`/atomic invariants**: never delete dead-result `ldar*`/volatile loads in `rega`; never use `wzr`/`xzr` as destination of ARM64 LSE acquire RMWs; preserve load sign/zero-extension in `mem.promote`; keep volatility orthogonal to `MemoryOrder.RELAXED`; scope GVN across `J.jmptab` switch arms (never blanket dominator-only GVN, which regresses JIT `jnz` diamonds); emit per-SP-change ARM64 CFA rows; fail closed on unsupported `__int128` / Linux `long double` runtime lowering | docs/146 |


## 4. Other systems, briefly

What `paal` takes from each and where it parts ways (longer version in docs/73):

- **CPython's specializing interpreter** (the baseline to beat, and Tier-1's hint source). A PGO+LTO build is fast:
  in-place specialization, inline Python frame pushes, ~240 KB code footprint. `paal` transcribes its specialized forms,
  sniffs its live specializations as `InterpreterHints` in Tier 1 (`paal/hir/profiling/hints.py`), and goes far past it
  with SSA passes, deep inlining, frameless calls, and escape analysis. Under a PEP 523 eval-frame hook, CPython
  disables inline frame pushes (15–17% tax on uncompiled code); `hookless=True` avoids the hook via batched
  `vectorcall` swaps + `sys.monitoring`.
- **CPython's copy-and-patch JIT**: does not support free-threaded builds; unrelated. Its Tier-2 dict-watcher global
  folding inspired `paal`'s watched globals and `DepSet`.
- **HotSpot**: the overall model (section 2.2) — tiered profiling, speculative guards, deep non-pure inlining,
  multi-frame deopt reconstruction (`paal_hir_frameless_finish` / `paal_hir_finish_pushed`), partial escape analysis,
  dependency invalidation (`PaalDepBlock` via watchers), hot/cold layout. Not taken: a heavy C1-style baseline tier
  (CPython's specializing interpreter already profiles).
- **V8**: Maglev is `hir`'s closest structural kin (flat CFG of typed SSA with frame states and explicit representation
  conversions, not sea-of-nodes). Property-cell / protector dependencies -> `DepSet` watchers.
- **Graal**: precedent for a compiler written in the language it compiles; partial escape analysis with cold-path
  materialization (Stadler et al.) -> `paal/hir/passes/escape.py`.
- **CinderX**: proof a stock CPython extension JIT works and model for HIR refcount optimization (`OptimizeRefcounts`).
- **PyPy / LuaJIT**: method-at-a-time fits flat glue profiles better than tracing; shared idea of materializing virtual
  objects/iterators/frames only on escape or guard exit.
- **Self**: type feedback, polymorphic inline caches (`Receivers`/`Callees` PICs), and specializing inlined callees to
  *their caller's* types.
- **QBE**: `paal/qbe` started as a faithful Python port of QBE and has since diverged extensively (de-textified
  in-process builder, `ldarl`/`stlrl`/`casb` atomics, hardware `sqrtd`, interference-graph stack coloring, cold spill
  sinking, ARM64 literal pools & `stp`/`ldp` pairing, AMD64 addressing/zeroing/remat improvements).


## 5. How the code got here

Condensed history of all 100 dev logs (00–99 + pre-100 cleanup). All dates are 2026.

### 5.1 Charter and proof (docs 00–06, May–June)

Charter (docs/00): unmodified functions via PEP 523 eval-frame hook, free-threaded from day one, Python compiler, narrow
C++ kernel, background compilation, fail closed ("refuse, don't miscompile"). Hand-assembled `a + b` on arm64 quickly
gave way (docs/05–06) to bytecode **recipes** extracted from CPython's `bytecodes.c` (`paal/pyops` -> `paal/opinfo`),
lowered to MIR -> `pyqbe` -> `pyasm`. `amd64` followed via target flip (docs/07).

### 5.2 The baseline tier: breadth (docs 07–23, July)

The original "baseline" tier unrolled bytecode with all state in `frame->localsplus`, reaching 96% opcode coverage
(docs/15, 21). Optimizing ideas then grew as modes of that same lowering: type feedback (16), virtual operand stack
(17), guarded int fast path (18–19), method IC (20), **deopt to the interpreter** via sentinel return (22), and an
"optimizing tier" (`opto`, 23). Docs 18, 19, and 23 each called for a typed middle IR; it waited four more months.

### 5.3 The numeric detour (docs 24–33, July)

Unboxed forwarding, loop-carried unboxed locals, float support, and *pure*-method inlining beat the interpreter on seven
arithmetic loops (0.17–0.67x) — while spawning five overlapping, fragile partial reinventions of SSA inside one lowering
pass.

### 5.4 Platform and pin (docs 30–36, July–Nov)

First darwin-arm64 run caught latent assembler immediate bugs and silent compile-thread deaths (30–31). The CPython pin
locked to 3.14.10t and became enforced across build, import, generators, and `test_pin.py` (35–36). Fixed recursion
guards and dangling `tstate->current_frame` under jitted callers (32, 34).

### 5.5 Re-aimed at glue (docs 37–49, Nov 8–9)

docs/37 pivoted from numeric loops to glue (where the JIT was 3–10x slower). Lock-free hook, `paal/cpy` runtime IR
macros, attribute/method/slot/global caches, direct calls, iteration fast paths, exceptions/tracebacks/pdb/`f_locals`
fidelity (41), escape-analysis design & owner rulings (46, 48). First real workload (`http_ping`, 48–49) ran 818 us vs
interpreter's 482 us.

### 5.6 The real program (docs 50–58, Nov 10–12)

Attribute forms, compile throughput (hot/cold refcount split, subprocess compile workers, 52–54), hot/cold block layout
(largest single win of the month, 54), watched globals via dict watcher (55), 2 MB huge-page code arena (56), records
instead of text between MIR/QBE/ASM (57–58), and a 32-bit `jnz` mask bug fixed (58).

### 5.7 Honest numbers, and other people's tests (docs 59–65, Nov 12–13)

Fixed `bench real` printing the wrong tier (59); ABC `isinstance` caching keyed on `abc.get_cache_token()` (60);
generators/coroutines/asyncgens compiled and **`paal.tools.soak`** launched against CPython's own stdlib test suite,
immediately catching a longstanding double-close bug (61–62); eliminated all heap scans and compiler STW pauses (63);
`pyqbe` diverged from C QBE for 3.6x faster compiles with byte-identical output (64–65).

### 5.8 `rote`, and the PGO+LTO correction (docs 66–72, Nov 13–16)

Built `rote` (unrolled specializing interpreter reading live caches, 66, 69). **docs/68 discovered pyenv's default
CPython was plain `-O3`, 1.55x slower than a release PGO+LTO build**; all measurements switched to PGO+LTO. On real
code `rote` lost (1.02–1.26x); on Zen 2 front-end I-cache/branches dominated while on M4 **frames** dominated (70–71),
with the purity wall refusing 50–86% of unspliced calls and each unspliced call costing 221 frame instructions (72).

### 5.9 `hir` founded (docs 73–78, Nov 17–18)

Two assessments (docs/73) diagnosed values/facts dying at every seam and purity blocking inlining; the owner chose a
greenfield typed-SSA engine: **`paal/hir`**. Ground broken in six hours (74) around *"an instruction is typed or it is
itself"* (`Generic` fallback), plus `hookless=True` mode. Removed an over-engineered compiler-isolation import hook
(75). Exposed the asyncio frame bottleneck (76). Owner mandated full decoupling from `baseline` and zero real frames on
inlined fast paths (77). Per-site storm tracking, exception `Landing`s, and typed attrs/globals/calls put `hir` 2–4%
ahead of `baseline` (78).

### 5.10 Decoupling, self-profiling, backend code quality, and parity (docs 79–87, Nov 18–21)

- **HIR's own calls, `Leaf`, and non-pure spliced bodies (docs/79):** `Call`/`CallKnown`/`CallC`/`CallBuiltin`, one
  `opinfo`-driven `Leaf` lowering 50 opcodes, and `CalleeFrame` + `Resumed` allowing attribute-storing and partially
  untyped bodies to splice without purity.
- **Direct entries & the Zen 2 cache-line cost model (docs/80–81):** Per-function direct entries saved instructions yet
  slowed `http_ping` **+5%** from +833 executed 64B cache lines. Moving checks into shared stubs recovered it, and
  profiling established Zen 2's core rule: **~50 cycles per executed 64B line of generated code vs ~1/3 cycle per
  instruction in shared code** (confirmed by Zen 2 hardware counters in docs/82: ~8,100 L1i misses + ~8,000 branch
  misses/request). Reordering `Release` refcount checks for straight-line fall-through cut `http_ping` **-6.5%**.
- **Full decoupling from `baseline` (docs/82–84):** Removed `GuardNoFrameObject` after calls (`3,158 -> 472`), moved
  generic lowering and site planning into `hir` (82), deleted the last `_Lowering` import (83), and gave `hir` its own
  policy-driven Tier 1 (`tiers.py`), centralized `Probe`-based profiling (`paal/hir/profiling/kinds/`), and
  `InterpreterHints` (84).
- **Backend code quality (`amd64` + `arm64`, docs/85):** Exact interference-graph stack coloring, cold spill-store
  sinking (`sink_cold_spills`), ARM64 PC-relative literal pools + `stp`/`ldp` pairing + `csel` (**-16.8% arm64 code**),
  AMD64 addressing/zeroing/fusion (**-6.8% amd64 code**). AMD64 `.text` literal pooling was ablated and reverted
  (+1.7–2.5% Zen 2 regression from L1D/D-TLB pressure).
- **Measurement-driven parity exceeded (docs/86–87):** Added `x/hirforms.py` and 14 typed forms (`CallRecord` for
  NamedTuples/dataclasses, `StrEqual`, `GuardEmptyDict`, `Truth`, `Item`, cached `IsInstance`, `super()`, `obj.__dict__`,
  closure splicing, capped number-local exit boxing). `hir` reached 0.61–0.71x of `ceval` (10–18% faster than
  `baseline`), and `make check` (`flake8` + `ruff` + `mypy`) became the strict commit gate.

### 5.11 Lazy callee frames, PICs, baseline removal, passes, and escape analysis (docs 88–93, Nov 22–26)

- **Lazy callee frames & CFG/loop splicing (docs/88):** `paal_hir_push_callee` / `leave_callee` / `own_pushed` /
  `finish_pushed` push borrowed `_PyInterpreterFrame`s only around un-inlined call-outs inside spliced bodies (depth 3,
  gated for I-cache), replacing tree splicing with RPO CFG + loop splicing and adding `FoldConstants` and
  `EliminateGuards`.
- **Polymorphic PICs, default direct entries, constructors & wrappers (docs/89):** 2–4-way `Receivers` PICs,
  `direct_entries=True` enabled by default for `hir`, native `SEND` stub, general heap-class constructor splicing
  (`AllocInstance` + `__init__`), `(*args, **kwargs)`/`kwonly` splicing with `VirtualTuple`/`VirtualEmptyDict`,
  spliced comprehensions, folded inline budgets (`real` down to 0.56–0.68x).
- **Lock-free probes, holdback, & special splicing (docs/90):** Lock-free `paal_dict_probe_pure` and
  `paal_resolve_method`, `VirtualBoundMethod`, unprofiled-callee holdback (cutting settled leaves/req to **0.0**),
  context-manager / `__getitem__` / property-setter splicing, `KeyError` landings, lock-free fresh stores
  (`real` down to 0.51–0.60x).
- **`baseline` removed & `qbe` de-textified (docs/91):** Deleted `paal/baseline/` (`-18.3k` LOC; `DEFAULT_ENGINE='hir'`),
  decoupled `paal/rote`, renamed `pyqbe`/`pyasm` -> `qbe`/`asm`, split `qbe/parse.py` so normal compiles never import
  text parsers, and added `x/selfcompile.py` (99.9% of `paal/` compiles cleanly on `amd64`+`arm64`).
- **HIR passes & decomposition (docs/92–93):** Extracted `Inliner` and `CalleeResumer`; added `ForwardLoads`,
  `SimplifyCfg`, watcher-driven compile dependencies (`DepSet` / `PaalDepBlock` replacing polled guards with one
  validity word + `CheckDeps`), `OptimizeRefcounts` (pair cancellation, cold `Dup` sinking, `NO_FINALIZER` downgrade),
  `EscapeAnalysis` (`VirtualTuple`, `VirtualSeqIter`, `VirtualEnumIter`, `CallMapCtor`), and per-thread `PaalVirtPool`.
  `real` workloads dropped to **0.35x–0.56x** (`http_ping` 0.56x, `marshal` 0.35x, `json_stream` 0.52x, `sql_render`
  0.37x).

### 5.12 `pyperformance`, `paal/llpy`, frameless entries, `vault`, `viz`, and zero-alloc coroutines (docs 94–99 + pre-100)

- **Upstream `pyperformance` harness & compiler GC hygiene (docs/94–95):** Added `ref/pyperformance` (99 manifest / 127
  sub-benchmarks) and `paal/tools/bench_pyperf.py`; eliminated compiler GC cycles (`95k -> 0` per compile); added atomic
  worker compile dedup (`IDLE/QUEUED/IN_FLIGHT/REQUEUE`), polymorphic `int|float`, `array.array`, `Set*`/`DictPop`,
  `VirtualRangeIter`/`VirtualTupleIter`, and `big_ints` promotion. `pyperformance` reached `0.844x` (`0.802x` excl. 3 GC
  benches); offline QBE+ASM self-accel hit `0.702x` amd64 / `0.744x` arm64.
- **Pure-Python `paal/ll` AST-to-MIR compiler (docs/96):** Built typed-Python AST->MIR compiler (`paal/ll/`, later
  renamed `paal/llpy/`), shrinking `_rt/helpers.cc` by **-61%** (`8,028 -> 3,134` lines, `190 -> 45 H(...)`). Added
  inline MIR/QBE atomics (`ldarl`/`stlrl`/`casb`), 59-bit 2-digit `Rep.INT` + unboxed bitops, and `@mir_inline` MIR
  fast paths. QBE+ASM self-accel broke `0.634x` amd64 / `0.688x` arm64; `pyperformance` hit `0.816x` (`0.772x` excl.
  GC).
- **Architectural profiling & frameless direct entries (docs/97):** Hardware-sampled 22 workloads (`ipsampler.so`),
  proving `ceval` exits are ~1% while C-API/`__tls_get_addr`, eager frames, FT locking, short-lived objects, and cold
  stub bloat dominate. Implemented cold leaving-stub dedup, fast Tier-1 compiles, `paal_st_head` single-threaded
  lock-free gate, per-thread float/int freelists (zero `__tls_get_addr`), **`fast_frameless_entry`** (register-passing
  frameless calls with cold-path frame reconstruction), `VirtualRecord` across joins + dunder binop splicing + hardware
  `sqrtd` + `ListReversePrefix`, and migrated 18 more helpers to `paal/ll` (`helpers.cc` down to **29 `H(...)`**).
  `pyperformance` broke below `0.80x` (`0.787x` all / `0.742x` excl. GC; `fannkuch` 0.17x, `spectral_norm` 0.07x).
- **Pure-Python builtins, `miss_store` PICs, `vault`, and `viz` (docs/98):** Added `paal/ll/builtins.py` (callback-free
  `all`/`any`/`sum`/`list`/`tuple`/`set`/`min`/`max`/`map`/`filter`/`list.sort`/`sorted` via `_ll_call1_fast`),
  frameless closures, zero-deopt `Optional[T]` & pure `_asyncio` getsets, cold-miss `miss_store` instant PIC upgrades
  (-25% suite-wide deopts), managed-dict class-default `LoadField`, opt-in **`paal/hir/vault/`** disk code cache (253
  `ll` stubs reload in 26 ms vs 6,133 ms cold, 235x faster), and opt-in **`paal/viz/`** zero-dependency static HTML
  inspector & `JitTrace` recorder.
- **Heap-neutral escape, zero-alloc sync coroutines, full-chain frameless PICs, & `ll` strings (docs/99):** Added
  `paal/pool.py` clean-heap compiler pool (fixing GC-heap regressions), B2 write-through loop-carried scalar field
  caching, B3 `VirtualRecord` + virtual `ListSlice`, iterative `yield from`, **zero-alloc direct sync `await`**
  (`coroutines` **0.07x**, `asyncio` tag **0.863x**), pure `sum`/`any`/`all` genexpr fusion, expanded frameless ABI (up
  to 7 args + framed->frameless auto-chaining), 2–4-way dynamic `Callees` PICs, `IntToStr`/variadic `StrConcat`/7
  compact-ASCII `str` methods, `VirtualDictIter` (`glue2:dict_items` 0.15–0.18x), and extended `KeyError`/`AttributeError`
  landings (`glue2:try_except` 0.20x). `pyperformance` hit **0.741x** all (121) / **0.703x** excl. 3 GC benches (118),
  99/99 manifest OK.
- **Pre-100 structural cleanup (Dec 1–2, commits `6125fc5..d3de639`):** Renamed `paal/ll/` -> **`paal/llpy/`**;
  modularized `paal/_rt/` from 4 `.cc` files into 12 `.cc` + 13 `.hh` files (`calls`, `codememory`, `codestate`, `eval`,
  `helpers`, `hir_frames`, `layout`, `noted_types`, `plans`, `python.hh`, `raii.hh`, `rt`, `virtpool`, `watches`, with
  `helpers.cc` at 1,041 lines / 29 `H(...)`); added `python -m paal` CLI (`paal/cli.py`, `__main__.py`); separated
  `paal/viz/viz.{html,css,js}`; removed `ref/{cinderx,pypy}`; improved QBE `isel`/`rega`/`remat`/`pair`; refreshed
  `README.md`.

### 5.13 The tree today (just before docs/100)

| package | what it is | lines (tests) |
| --- | --- | --- |
| `paal/_rt` | modular C++20 runtime (12 `.cc`, 13 `.hh`): hooks, direct/frameless calls, lazy frames, virtpool, ABI layouts, plans, watchers, `CodeMemory`, 29 remaining helpers | 11,559 |
| `paal/pyops`, `paal/opinfo` | CPython's bytecode DSL extracted; opcode recipes over values | 5,965; 6,914 (387) |
| `paal/bytecode`, `paal/sites` | decoding, exception tables, shared site caches & planners | 550 (255); 1,169 |
| `paal/cpy` | CPython object protocol as MIR macros (stackrefs, refcounts), expanded late | 2,058 (1,063) |
| `paal/mir` | target-independent MIR builder, nodes, peepholes, workers, backend driver | 1,397 (237) |
| `paal/qbe`, `paal/asm` | pure-Python QBE SSA backend & `amd64`/`arm64` assembler/disassembler | 25,260 (4,615); 8,271 (2,584) |
| **`paal/llpy`** | pure-Python AST->MIR intrinsic compiler & **269** immortal native stubs + inline MIR templates | 13,563 (657) |
| **`paal/hir`** | **default optimizing JIT engine**: `ir`, `lifting` (+`Inliner`), 11-step `passes`, `lowering` (+`frameless`, `resuming`, `deps`, `entries`), `profiling`, `runtime` | 43,735 (22,443) |
| `paal/hir/vault` | opt-in persistent disk code cache (relocatable native artifacts, stubs, profiles; off by default) | 8,949 (2,450) |
| `paal/rote` | independent template-style baseline engine (0 imports of `paal/hir`) | 5,758 (3,769) |
| `paal/viz` | opt-in JIT trace recorder & zero-dep static HTML inspector (`viz.{html,css,js}`) | 1,988 (261) |
| `paal/tools`, `paal/utils` | `bench`, `bench_real`, `bench_pyperf`, `bench_qbe`, `soak`, `footprint`; compiler utils | 4,705; 9,061 (9,259) |
| `paal/tests` | shared end-to-end JIT test suite (also run with `--hookless` and `--engine rote`) | 14,756 |
| `x/` | measuring, profiling, self-compile, and `qemu-aarch64` (`x/a64/`) tooling | — |

### 5.14 CPython 3.15t upgrade, PyPy-gap opts, FT GC, 18 `bench_real` apps, and `llpy` exact types (docs 100–106)

- **CPython 3.14.10t -> 3.15.2t upgrade (docs/100):** Adopted 3.15's 2-slot virtual iterator protocol
  (`(seq, TagInt(idx))` / `(iter, NULL)`), `RESUME` cache word + `<genexpr>` offset-6 prologue, 12
  `LOAD_COMMON_CONSTANT` entries, renumbered `PyFrameState` + `generator_return_kind` + atomic CAS, unified
  `_PyStackRef` tagging (`Py_TAG_BITS=3`, **`PyStackRef_NULL_BITS=1`**), 16-byte `_Py_LocalMonitors`, Tachyon
  `last_profiled_frame`, critical-section `tstate` arg, `_PY_NSMALLPOSINTS=1025`, PEP 810 lazy imports (exact
  point-of-import, zero hot overhead), PEP 814 `frozendict` (incl. split-table safety), and PEP 661 `sentinel`. Fixed
  lossy `IntToFloat` (`|x| <= 2**53`), `LOAD_SPECIAL` pending-call guard, `arm64` `rega.py` dead-result deletion on
  `casb`/`ldarl`, and `_Py_Finalize` `types.mutex` deadlock via `atexit` shutdown.
- **PyPy-gap numeric, string, & OOP opts (docs/101):** `ArrayBuf`/`ArrayLen` + unboxed `array.array('d'|'i')`,
  `BytesSliceToInt`/`StrOrdItem`/`FloatTrig`/`FloatToInt`, `Branches` profiling probe + cold-branch pruning, dominator
  dict CSE/hoisting, FT inline probe-0 dict fast paths, `list`/`tuple` subclass specialization, and `NO_FINALIZER`
  refcount upgrades; cut `pyperformance` geomean **-10.8%** (`0.721x -> 0.643x` on 3.14.10t PGO+LTO;
  `scimark_sparse_mat_mult` `0.013x` beating PyPy).
- **FT GC, frameless/lockfree, & string perf (docs/102):** Added persistent `paal-pool` clean-heap thread + idle
  dirty-worker recycling (eliminating 3.15t mimalloc GC segment pinning), `O.stlrb` atomic release store for generator
  yield, depth-1 `paal_yf_step`, 0..7-arg frameless dispatch in `CALL_FOUND`/`CALL_VEC`/`call_ex` (capped at `48 KB` /
  `128` blocks / `48` locals), `@mir_inline try_close_float_freelist_inline`, FT lock-free `list`/`dict`/`set` reads
  (dropping `ST_HEAD_ADDR` crutches), and 128-bit ASCII `frozenset` bitmasks (`pyperformance` 114 ex-gc/startup
  `0.659x` on 3.15.2t PGO+LTO).
- **18 `bench_real` workloads (docs/103):** Expanded `paal.tools.bench_real.workloads` from 4 to 18 lazy-imported
  workloads (`http_sha1`, `minitui_pdcmark`, `minitui`, `qr`, `dataclasses`, `docwrap`, `abnf`, `jmespath`, `jq`,
  `btreeseq`, `btreemap`, `cbor`, `goyaml`, `reflect`).
- **Callsite static-type specialization in `llpy` (docs/104):** Added `emit_inline(..., exact={'dict_obj': frozendict})`
  (~40 lines in `paal/llpy/compiler.py`, restricted strictly to immutable static types — heap types and `ModuleType`
  refused), folding `ob_type` checks and cutting `frozendict` probe instructions by up to 57% and micro-loop wall time
  10–15%. Also surfaced `schedutil`/layout measurement traps and the `shutdown_runtime()` -> `paal_st_head = 0` caveat
  in 5 footprint tools.
- **Real-workload profiling, scratch GC leaks, & `llpy` specialization (docs/105):** Eliminated all 5 `paal-scratch`
  mimalloc GC leaks (`jq` `gc.collect(0)` `-55.4%`), adding `paal/bytecode/codeattrs.py` (avoiding `_co_cached` leaks).
  Landed FT `bytearray`, fused single-alloc `TupleSplice`, widened frameless (`kwonly`, `CALL_BOUND`, cold exc tables),
  2–6-way class-identity `LOAD_ATTR` PICs, pure-Python `CallLruCache` + `DictLookupTuple2` + `BisectInt` + `PolyEq` +
  `COMPARE_OP` dunder splicing — pushing 18-app `bench_real` geomean to **`0.487x` (`2.06x` vs 3.15.2t PGO+LTO)**.
- **Self-accel readiness analysis (docs/106):** Diagnosed the 5 blockers separating offline QBE+ASM self-compile
  (`2.00x` cached steady) from live runtime `self_accel=True` (subprocess wall, queue starvation, scratch
  `PyWeakref_NewRef` pinning, lazy stub / `_LFLAG` re-entrancy, and uninstall/hookless edges).

### 5.15 TSan/ASan MIR passes, `paal/asm`, structs/arenas/`[UB]` (`Layers 1–6`), `dc.Soa`, and `self_accel` (docs 107–111)

- **TSan support (docs/107):** Added 3-layer ThreadSanitizer support (TSan CPython, TSan `_rt`, QBE `O.retaddr` +
  `paal/mir/tsan.py` with zero non-TSan overhead), immediately catching and fixing **8 real concurrency/ordering bugs**
  — notably a 22-site double-`OB_MUTEX_OFF` bug in `llpy` (now banned at compile time), unsynchronized
  `PyFunction_AddWatcher`/`PyType_AddWatcher` (fixed with STW), missing ARM64 acquire/release loads, and TLBC
  inline-cache races (`paal_copy_opcodes_atomic`).
- **`paal/asm` performance (docs/108-paal-asm):** 6 waves of eager per-arity dispatch tables, O(1) bit-math logical
  immediates, slotted branch patches, fast single-pass layout, bucketed decoders, and `str.find`/`split` lexers
  accelerated `raw encode` **2.57x–3.45x** (~1 us/insn), `assemble_text` **2.34x–2.90x**, and `arm64 raw decode`
  **22.45x** with 100% SHA-256 byte parity.
- **Runtime consolidation, structs, arenas, unboxed ABI, & 3.15.3t (docs/108-self-accel):**
  - Direct MIR->QBE `Fn` construction (no intermediate IL records), non-GC C++ `RawWords`/`ProfileStore`
    (`paal/_rt/words.cc`), `PaalStructMeta` (`paal/_rt/structs.cc`: `no_gc`/POD/atomic cached hash) + HIR
    `LoadMember`/`StoreMember`, and a 512 MiB 64 KiB-slab VA-cage **`Arena`** (`paal/_rt/arena.cc`, biased slab
    refcounts, ~96% TLS slab reuse, `ll_arena_alloc_fast`, adopted across 270+ compiler IR classes).
  - **CPython 3.15.3t upgrade** + `UPGRADING.md` + mandatory `# cpy:` annotations in `paal/llpy/lib/`.
  - **Layers 1–6:** `GuardVersionSet`, deopt-storm backpressure & 5s rate windows (`deopt_storms_1`/`2`),
    `AnalyzeIntRanges` (dominator interval analysis), pure-Python `array.array`-backed `paal/utils/collections/`
    (`BitIntSet`, `SparseBitIntSet`, `HashIntSet`, `IntIntMap`, `IntMap`, `IntList`), packed 32-bit `qbe.Ref`, typed
    **unboxed-int frameless ABI `[UB]`**, loop `array.array` lock elision, unboxed locals preserved across frameless
    calls, frameless `list.clear()`, pure-Python `inline=True` dataclass flattening, CI/autoload (`PAAL_CONFIG`), and
    19th workload `astvm`. QBE 43-jitcase self-accel dropped from `5.75 s` -> **`2.865 s`** `amd64` / `3.345 s` `arm64`.
- **Pure-Python `dc.Soa[T]` & post-mortem (docs/109):** Built `@dc.class_extra_options(soa=True)` columnar storage +
  view proxy and landed general clobber-aware `ArrayCache`, loop-exit `VirtualRecord`,
  `ForwardLoads._forward_nonescaping_write_once`, and surgical decomposition of 4 giant QBE methods (`_sel`, `spill`,
  `rega`, `_doblk`). Unplugged `dc.Soa` from QBE `Tmp`/`Ins` after measuring ~+1.0 s regression on 4-item `Blk.ins`
  blocks, while keeping `dc.Soa` and all general wins — pushing QBE 43-jitcase self-accel to **`2.766 s`** `amd64`.
- **ASan support (docs/110-asan):** Added 4-layer AddressSanitizer support (ASan CPython, ASan `_rt`, redzoned
  QSBR-safe `Arena`, `paal/mir/asan.py` using `__asan_{load,store}N_noabort` + 8B-aligned packed stack slots, Vault
  ASLR relocation + Shadow VMA filtering), with 9 live proof-of-life bug catches and 0 ASan reports across 253+ tests.
- **Live runtime self-acceleration (docs/111):** Resolved all 5 `docs/106` blockers as opt-in
  `paal.install(..., self_accel=True)` / `paal --self-accel` (off by default): in-process FT QBE+ASM on
  `ScratchRunner`, user-first 4-queue scheduler (`self_compile_queue`/`self_tier_up_queue`), zero scratch
  `PyWeakref_NewRef` pinning, `DEFAULT_SELF_THRESHOLD=1000` / `DEFAULT_SELF_MAX_BYTECODE=4096` targeting
  `('qbe', 'asm', 'cpy', 'mir')`, clean `paal.shutdown()`/`atexit` lifecycle.

### 5.16 CFG-wide PEA, virtual containers, pattern matching, Deopt Mini-VM, `pygen` AOT, and fuzzing (docs 110, 112–115)

- **Unified CFG-wide PEA & Optimization Garden (docs/110-pea):** Added native HIR `struct` ops
  (`StructPack`/`StructPackInto`/`StructUnpack*`) + `LoadUnaligned`/`StoreUnaligned`, created the 42-test zero-mock
  `paal/hir/tests/garden/` suite, and replaced 10,859-line `escape.py` with declarative RPO CFG-wide PEA
  (`paal/hir/passes/escape/pea/`: `model`, `effects`, `analysis`, `commit`) with cold-branch edge sinking, loop-header
  speculation, nullable virtual merges, universal `VId` abort propagation, and 6-stage SSA refcount commit (`raytrace`
  **1.72x**, `await_chain` **1.52x**, QBE GC `-2.8x`, deopts `-41%`). Fixed a pre-existing C++ TSan race by calling
  `paal_rt_frame_ensure_thread_bytecode` in `paal_hir_finish_pushed`.
- **Virtual mutable containers, PEA-aware inlining, & next-gen dataclass study (docs/112):** Modularized
  `pea/analysis.py`, added `BuildDict`/`VirtualList`/`VirtualDict` (`ListDesc`/`DictDesc`), non-null receiver tracking,
  PEA-aware inlining discounts + callee spliced-exit attribution, disjoint-type `IS_OP` folding, loop scalar local box
  elision, and `bytearray` `ArrayBuf` hoisting. Fixed 9 soundness bugs via 5-round `--full` soak & `--hir-refs 8`.
  Excluded `astvm` from default `bench_real` sweep. QBE 43-jitcase hit **`2.772 s` (`6.81x` vs ceval, 0 ms settled
  GC)**, `bench_real` 18 apps hit **`0.456x` (`2.19x`)**, 18-app `pyperformance` dropped **-9.8%** (`0.911x` vs L6),
  and `bench_dc_next.py` benchmarked `PackedByteArrayVec` (`11.8x`), `FlatSoa` (`42.1x`), and sentinel `__replace__`
  (`125x–202x`).
- **Typed pattern matching & `OpTraits` (docs/113):** Assigned dense `OP_ID` (`0..195`) + `OpTraits`
  (`paal/hir/ir/optraits.py`, retiring ~675 lines of `isinstance` tuples that are 16.4x slower than `frozenset` checks)
  and built `paal/hir/matching/` (Maranget decision-tree compiler + Species C `fusions.py`), migrating `FoldConstants`,
  `AnalyzeIntRanges`, `Lowerer._op`, PEA stepping, and set fusions below the 4 KB self-accel cap (`AnalyzeIntRanges`
  **3.60x**, `EscapeAnalysis` **1.40x**, 12-pass HIR **1.21x** under 4 KB self-accel).
- **Cold-code reduction & Deopt Mini-VM (docs/114-cold-code):** Gated inline float-freelist release on `float`, added
  HIR-agnostic QBE `.cold` spill/reload hoisting & edge inlining, added generic QBE **`O.coldmap`** stackmaps
  (`coldexit`/`coldmap`, 2-insn per-site stub + shared trampoline, zero register demand), and built
  **`paal/_rt/deopt_vm.cc`** (`PDVM` v2 compact binary table + bytecode interpreter for all 6 cold-exit families, Vault
  `CACHE_FORMAT_VERSION=8`). Cut active executable code **-32.4%** on 18 `real`, **-47.1%** on `self_accel_qbe`, and
  **-35.6%** on `self_accel_hir` (and compile wall time `-16.6%` to `-18.0%`) with zero hot-path regressions (`0.50x`
  geomean on `real`).
- **`pygen` & AOT dataclasses / matchers (docs/114-pygen):** Built stdlib-only `paal/utils/pygen/` codegen substrate,
  rebuilt `paal/utils/dataclasses/` around two-stage AOT (`ClassOptions`/`FieldOptions`, `ProcessorPhase`,
  `gen_replace`, modular `inline/` & `soa/`, unified `__paal_dataclass__...__` prefix, `# @paal-generated`,
  `clone_attr_code`), and migrated `paal/hir/matching/` to sibling `_matchers_*.py` AOT modules (`make gen` 100%
  idempotent).
- **Differential JIT fuzzing system (docs/115):** Built coverage-guided multi-engine differential fuzzer
  (`paal/tests/fuzz/`: pure-stdlib Python 3.15 source profiles, 3.15.3t bytecode assembler & bizarre-bytecode/malformed
  profiles, validity-preserving mutators, chaos/MT/monitoring/Vault cross-ASLR modes, delta-debugging shrinker). Burn-in
  immediately caught and fixed 3 real bugs, including a critical Vault tautological `GlobalValueCheck` (fixed via
  canonical-primitive priority + `ValueEqualCheck`/`ObjTypeRef`) and `bad_bytecode` fail-closed decoding.

### 5.17 Monolith decomposition, code reclamation, 3.15t utils, acyclic DAGs / debug, and concurrent GC (docs 116–121)

- **HIR matching expansion & Tier 1–4 monolith decomposition (docs/116, 117):** Expanded `paal/hir/matching/` (keyed
  dispatch, negation/trait patterns, `infallible=True`, exact-root `Call`, descriptor binding) to **26 AOT matchers**
  and decomposed all major HIR monoliths (`lifter.py`, `calls.py`, `hoisting.py`, `refcounts.py`, `vault/reloc.py`,
  `escape/{fusions,iters}.py`, `pea/{analysis,finalize}.py`, `lowering/builtins.py`, `mirlowering.py`, `inlining.py`) —
  dropping functions `>= 12 KB` in `paal/hir` from **25 -> 0**, speeding up `verify` **2.4x** and `hir_passes`
  **1.20x** with exact offline codegen parity.
- **Executable code memory reclamation, `MAP_JIT`, & opt-in eviction (docs/118):** Replaced append-only retired code
  memory with lifetime-segregated 2 MiB pools (`stubs`, `transient`, `optimized`), O(log F) coalescing allocator with
  empty-chunk `munmap`, Linux `membarrier(SYNC_CORE)` on VA reuse, native macOS `MAP_JIT` + per-thread hardware W^X,
  trap-byte poisoning (`0xCC`/`brk #0`), **Design A zero-STW safe reclamation** (`paal/_rt/reclaim.cc`: per-thread
  `ThreadCodeState` PC stack + 7-insn frameless boundary epoch + CPython QSBR), full Vault relocation parity, and Stage
  3 opt-in clock/second-chance eviction + hard cap (`paal.code_arena_stats()`, `paal.reclaim_code_memory()`,
  `CodeReclaimConfig`). Stage 1 pools and Stage 2 tracking are active by default; **background reaping
  (`reclaim_code=False`) and eviction (`max_code_bytes=0`) stay OFF by default**.
- **Native Python 3.15t `reflect`, `inject`, & `marshal` (docs/119):** Replaced legacy 3.8-era lite single-file modules
  with native 3.15.3t free-threaded multi-module subpackages (`paal/utils/{reflect,inject,marshal}/` — 110 modules, -46%
  vs `omcore`, PEP 810 `lazy` imports, AOT `_dataclasses.py`, kept `reflectlite.py` cycle-free for `dataclasses`/`pygen`),
  migrating `paal/autoload.py` and `test_cli.py`.
- **Sync debug mode, acyclic DAG inversion, & final monolith cleanup (docs/120):** Added interactive single-threaded
  `DebugConfig(sync=True, raise_on_error=..., compile_under_monitoring=..., run_under_monitoring=...)` +
  `InstallConfig`/`install_from_config` (`paal/config.py`), unified subsystem prefixes (`hir_*`/`ll_*`/`rote_*`, Vault
  `FORMAT_VERSION=3`), inverted `Lowerer`, `Lifter`, and `PEA` into downward-only acyclic collaborator DAGs (deleting
  `Lowerer.dispose()`, `Lifter.dispose()`, and PEA `finally:` hacks — verified with GC disabled), folded Tier-1
  scattered globals onto `JitRuntime`, decomposed remaining monoliths in `hir`, `llpy/lib/`, `llpy/compiler.py`, and
  `cpy/framesink.py` (**0 functions `>= 8 KB`** across `paal/hir`, `paal/llpy`, and `paal/cpy`), and improved offline
  frontend speed `-3.6%` and 4-app `bench_real` geomean to **`0.488x`** (0 differing across full 111-module soak).
- **Concurrent cycle collection for free-threaded 3.15t (docs/121):** Built a strictly C-extension, zero-patch,
  walled-off concurrent cycle collector (`paal/gc/` + single-file `paal/_rt/gc.cc`, 0 hidden symbols, 0 `RT_HELPER`
  additions, never imported eagerly by `paal`). Completed Stage 0 (recon probes, QSBR backlog measurement), Layer 1
  (2-level 32B-stride `MarkBitmap` + 18 safe LIFO DFS walkers using lock + plain `Py_INCREF`/`Py_DECREF` with zero
  permanent `ob_ref_shared` pollution and heap-edge protection for unlocked `list`/`set` comprehensions), and Layer 2
  (end-to-end `paal.gc.collect()` with single-shot PEP 442 finalizer/weakref parity, deferred refcounts, `unique_id`
  disabling, and abandoned-segment handling — cutting STW pause **15.5x** on 3.92M ASTs `381 -> 24.6 ms` with
  `left == 0` on all 16 workloads). Layers 3 (background daemon) and 4 (parallel STW #2 sweep, inline `ob_tid`
  verification, parallel mark) are designed in `docs/121`.

### 5.18 The tree today (as of docs/121)

| package | what it is | lines (tests) |
| --- | --- | --- |
| `paal/_rt` | modular C++20 runtime (18 `.cc`, 17 `.hh`): hooks, calls, `CodeMemory` pools, `reclaim`, `Arena`, `PaalStructMeta`, `deopt_vm`, `gc`, `words`, lazy frames, virtpool, layouts, plans, watchers, 11 `RT_HELPER`s in `helpers.cc` (30 `get_helper_addrs` total) | 27,218 |
| `paal/pyops`, `paal/opinfo` | CPython 3.15.3t bytecode DSL extracted; opcode recipes over values | 6,168; 7,356 (397) |
| `paal/bytecode`, `paal/sites` | decoding, `codeattrs` (zero `_co_cached`), exception tables, shared site planners | 718 (294); 1,390 |
| `paal/cpy` | CPython 3.15t object protocol as MIR macros (`framesink.py`, refcounts, stackrefs) | 3,371 (1,063) |
| `paal/mir` | target-independent MIR builder, nodes, peepholes, TSan/ASan passes, direct QBE driver | 3,065 (1,341) |
| `paal/qbe`, `paal/asm` | pure-Python QBE SSA backend (`O.coldmap`, `O.retaddr`, `O.stlrb`) & fast `amd64`/`arm64` assembler | 33,242 (5,212); 19,649 (2,584) |
| **`paal/llpy`** | pure-Python AST->MIR compiler (`exact` site-type specialization, `# cpy:` audited), **356** native stubs + ~190 `@mir_inline` templates | 22,060 (1,415) |
| **`paal/hir`** | **default optimizing JIT engine** (247 files, incl. `vault` 21,672 L & `matching` 10,304 L): acyclic DAGs, 196 ops, 26 AOT matchers, 15-pass pipeline, CFG-wide PEA, `DeoptEmitter`, 6 probes | 139,879 (44,231) |
| `paal/rote` | independent template-style baseline engine (0 imports of `paal/hir`) | 6,508 (3,764) |
| `paal/viz` | opt-in JIT trace recorder & zero-dep static HTML inspector (`viz.{html,css,mjs}`) | 2,467 (262) |
| `paal/gc` | strictly walled-off concurrent cycle collector (`paal/_rt/gc.cc`; Stage 0 + Layers 1–2 done) | 1,301 (1,116) |
| `paal/tools`, `paal/utils` | `bench`/`bench_real` (19 apps)/`bench_pyperf`/`soak`; `pygen`, AOT `dataclasses` (+`inline`/`Soa`), `collections`, `arena`, 3.15t `reflect`/`inject`/`marshal` | 12,869 (1,983); 45,432 (15,029) |
| `paal/tests` | shared end-to-end JIT suite + coverage-guided differential JIT fuzzer (`paal/tests/fuzz/`) | 29,260 |
| `x/` | measuring, profiling, `asmbench`, `selfcompile`, and `qemu-aarch64` (`x/a64/`) tooling | — |

### 5.19 Stress hardening, QBE/asm overhaul, narrow `big_ints`, LSM Vault, and UBSan (docs 122–128)

- **Compact dataclass reprs (docs/122):** Extended `paal.utils.dataclasses` with `repr_fn='or_none'` (inlined) and
  `'short'` (`short_repr`), applied across 61 core IR/compiler/runtime modules (plus bounded `Cls<len=N>` on
  `utils/collections`) and migrated high-impact `NamedTuple`s to frozen slotted dataclasses, eliminating multi-MB DAG
  repr blowups and arbitrary user `__repr__` calls.
- **10-hour stress, soak, fuzz, sanitizer, & benchmark session (docs/123):** Exercised full pytest, 111-module soaks,
  `1.35M` malformed bytecodes, `1.1M` fuzz deopts, 3-layer TSan, 4-layer ASan, and `qemu-aarch64` (`826+` passed, `0`
  ARM64 bugs), landing 23 fixes: sound cycle-aware memoization in QBE `copy.py:_dwl` (`12.6M -> 744` calls), hookless
  eager swap on attach + `wait_jit_idle()` flush (`richards` `4.04x` faster, real leaves `13x -> 2.6x`), `sympy`
  compile fixes 4A–4C (per-candidate `_single_tmp_live` `7.09x`, lean `first_tier_passes()`, `DEFAULT_MAX_BYTECODE_BYTES
  = 12288`, Smith's-rule queue priority, size-scaled thresholds, large-code storm dampening), `paal/_rt/gc.cc`
  single-STW `abandoned_os_list` walking + `AbandonedPolicy` (deleting unsafe cross-STW `Py_INCREF` in
  `abandoned_sweep_visit_cb`), 4-layer startup speedup (`import paal; paal.install()` `1,102.5 -> 47.3 ms` / `511 ->
  11` mods, `97.2%` AOT dataclasses, infix `|` + mypy plugin, lazy `install()`, `python_startup` `958 -> 53.9 ms`),
  `richards_super` `96 KB` frameless cap, `raytrace` periodic `BackEdge` storm exclusion, `safe_base_code_unit()`
  fixing malformed-bytecode `SIGSEGV`s, PEA critical-edge/`Resumed`/`dom_sig` fixes, `BackEdge(observed=True)` stack
  preservation, and free-threaded Vault dict-iteration snapshots.
- **QBE & `asm` correctness, codegen, and compile speed (docs/124):** Fixed in-memory linker data-section relocations,
  modulo-$2^{64}$ alias offsets, reassociated 32-bit immediates, 32-bit `jnz` GVN width, double-rounded `i64->f32`,
  `rv64` shifts/spills, memory-cycle parallel moves, ARM64 `x30` leaf frames, external symbol offsets, C aggregate ABI
  across `amd64`/`arm64`/`rv64`, and guard-page-safe `load_aggregate()`. Added direct compare-branch fusion and
  guarded-update flag reuse (`-6.8%` `amd64` / `-5.9%` `arm64` opt bytes; `-1.5%` to `-3.1%` 64B cache lines on core 4
  `real`), and sped up QBE compilation **`-21.8%` `amd64` / `-26.2%` `arm64`** (`54,000` QBE fuzzer + `12,280` C-interop
  ABI checks).
- **Narrow `big_ints`, `ClassMethodDescriptorType`, & parallel loop unpacks (docs/125):** Added `IntMask` +
  `ll_int_and_u59` + `infer_profile_big_ints` (breaking bitwise contagion from a single wide shift), recognized
  `ClassMethodDescriptorType` (`int.from_bytes` -> `BytesSliceToInt`), added loop symbolic scanning for parallel
  tuple-unpack rotations (`STORE_FAST_STORE_FAST`), gated Tier-1 `str.join` guards, and fixed inline `range(...)` comp
  virtualization — cutting unmodified `x/sha256.py` (160 KB) **`4.49x`** (`279.5 -> 62.2 ms`, `0.158x` / **`6.32x`**
  vs ceval, `0` deopts).
- **HIR Vault LSM `.pvpack` & `__pycache__/__paal__` (docs/126):** Replaced 1-file-per-function caches with immutable
  self-indexed `zstd` `.pvpack` v10 LSM packfiles routed to `<root_pkg>/__pycache__/__paal__/10/` (CPython `.pyc`
  semantics), lock-free `os.pread` readers, non-blocking `flock` compaction with live `.py`/`.pyc` dead-code GC, fast
  `scandir`/stamped epochs (`4.7x–74.5x`), `VaultConfig` / `python -m paal --vault`, and `python -m paal.hir.vault
  {info,compact,clean}` CLI.
- **20-hour stress session, cleanroom fuzzer upgrade, & `ST_HEAD_ADDR` deletion (docs/127):** Upgraded
  `paal/tests/fuzz/` with 16 targeted AST transforms (`asttransforms.py`), adaptive decaying-score mutations, PAAL
  introspection scoring, multi-factor corpus scheduling, long-lived session fuzzing (`session.py`), and `dc.Packed` /
  `ByteArrayNew` / `BytesNew` profiles. Ran `14.9M+` malformed bytecodes, `2.7M+` deopts, and `1,600+` soak
  module-runs (incl. quintuple combo & full 111-module 2 MiB code-reclaim soaks), fixing 15 real bugs: Vault
  `ClassAttrCheck` cross-process MRO validation, `AnalyzeIntRanges` spliced `Resumed` `dead_edges` silent wrong-code,
  `paal/_rt/gc.cc` deferring exact `PySet_Type` (PEP 649 unlocked `SET_ADD` UAF), detaching `PyMutex rt_lock` fixing
  STW deadlocks, `py_get_bytecode_copies` `co_tlbc` locking, `rote` atomic `tp_version_tag`, `SWAP 0`/`COPY 0` negative
  stack slots, raw `os.open` in Vault (avoiding mocked `builtins.open`), multi-worker Vault scratch-leak & dict-TOCTOU
  fixes, float-freelist release hints (`-9%` `nbody`), and **complete removal of `ST_HEAD_ADDR`** (also retired
  `paal/_rt/arena.{cc,hh}` to `x/` in `fd1b7aba`).
- **External black-box fuzzing & folded UBSan support (docs/128-ext, 128-ubsan):** Black-box `fusil` (445 sessions) &
  `lafleur` (833 mutations / 175 corpus scripts) caught QBE `RecursionError` under `recursionlimit=1000` (converted
  `cfg`, `gcm`, `copy`, `load` to iterative), Tier-1 & `read_only` Vault stub reuse gaps, `StormReviewer` local-class
  churn (`max_opt_compiles=12` + same-local sibling cascade), and `paal.autoload` subinterpreter noise; added cleanroom
  `deep_cfg_ssa`/`local_class_storm`/`hostile_protocols` profiles and aggressive GC/monitoring chaos. Separately folded
  Clang 18 UBSan (`-fsanitize=undefined -DPAAL_UBSAN=1`, `_Py_NO_SANITIZE_FUNCTION` on C++->JIT & type-erased indirect
  calls) into the ASan+UBSan+assertions build, catching and fixing a real `len==0` NULL `memcpy` UB in `codememory.cc`.

### 5.20 User-app profiling, audit & `memory_model='strict'`, S1–S6 & M1–M6 waves, and HIR capability DAGs (docs 129–133)

- **User-app profiling & initial high-ROI wins (docs/129):** Native SIGPROF (`ipsampler.so`), 64B cache-line, `[FL]`,
  PEA, and `ll_close_sr_if_nofin` audits across 18 `real` & 99 `pyperformance` apps traced the `docs/114` slowdown to
  92–100% rejection of uniquely-owned containers into `rt::hir_deopt_vm`. Landed Win #1 (`ll_close_unique_if_nofin`,
  slashing `deopt_vm` 73–87%, `genshi_text` `-39%`, `fannkuch` `-21%`, `json_stream` `-11%` insns), Win #2 (split-table
  managed-dict stores + spliced-callee reprofile wakeups, `sql_render` deopts `21,443 -> 0`), and Win #3 (inlining
  hookless-hot monitoring checks `-390` cache lines on `http_ping` + `GuardUnshadowed` elision), and laid out the
  S1–S6 / M1–M6 roadmap.
- **Audit fixes, zero-day catches, fuzzer oracles, & `memory_model='strict'` (docs/130):** Expanded `paal/tests/fuzz/`
  with compositional synthetic profiles (`synthgen.py`), whole-module refcount/pass-bisection/`--depth-sweep` oracles,
  and an isolated `_testcapi.set_nomemory` OOM harness (`oom.py`). Fixed all 12 confirmed audit bugs (`HIR-B1..B5`,
  `RT-B1..B9`) plus 2 zero-days (PEA nested `VirtualTuple` UAF, spliced `VirtualEmptyDict` detached materialization),
  and resolved `HIR-B1c` via configurable `memory_model: Literal['strict', 'relaxed'] = 'strict'` (`OpTraits.HEAP_FREE`
  allowlist, Vault variant isolation).
- **Roadmap S1–S5 (docs/131):** S1 widened `[FL]` allowlist (`LoadStack`, `TO_BOOL`, `CallBuiltin`, `Generic:LOAD_ATTR`)
  + `__contains__` splicing; S2 folded PEA `BuildTuple@Contains` + added inline-values (`__dict__`) `VirtualRecord` in
  `deopt_vm.cc`/Vault; S4 extended `ll_close_unique_if_nofin` (deferred-RC, no-cb weakrefs, iterators, subclasses,
  unique managed dicts, cap 32); S3 sped up `call_ex`/`call_kw_py`/`call_map_ctor` + `ll_load_method_cached`; S5
  tightened `COMPACT_MAX_{BLOCKS,OPS}` and gated straight-line `__init__` `StoreField` expansion — cutting `real` code
  size **`-6.0%`**, `http_ping` **`-7.8%`** (`-446` lines), `btreemap` **`-10.0%`**, `goyaml` `-4.5%`, `game:ray_nt`
  **`-34.1%`**, and fixing 3 unmasked PEA bugs (`pre_init_vids`, `_detect_new_rebound_local`, exact-frame `Box*`).
- **Roadmap S6 & M1–M6 (docs/132):** S6 added lock-free `_co_instrumentation_version` monitoring (`hookless` 7-app
  **`-13.5%`**, `sql_render` `-47.5%`, `abc_checks` `-76.6%`); M1 added QSBR lock-free `UnpackList` + loop/block
  `ArrayBuf('list')` locking (`nbody` **`-31.5%`** under `strict`); M2 accelerated generators/coroutines + hookless
  `gen_resume` tier-up (`await_chain` `-67.1%` hookless to `0.35x`, `json_stream` hookless `-11.6%`); M3 widened PEA
  across spliced constructors & `Resumed` cuts; M4 added zero-overhead caught control-flow exceptions (`cbor` `-8.2%`,
  `try_except` `-14.1%`); M5 polished `arm64` (`fl_state` 64-bit packing, relaxed probes, `Arm64MemReg`, 32-bit
  `stp`/`ldp`/`ldpsw`, `madd`/`msub`); M6 added acyclic tuple GC untracking, per-thread freelists, direct unique
  `_Py_Dealloc`, and lazy scratch-safe encoder tables (`jq` `-10.0%` hookless, `deltablue` `-7.8%` GC objs). 111-module
  soaks and Clang 18 ASan+UBSan+assertions caught and fixed `PopExcept` `EXTENDED_ARG` resume, `_Py_Instrument` sync on
  mid-function deopt, and `VirtualBoundMethod` double-close.
- **HIR capability decomposition & Vault config records (docs/133):** Deleted 4 god-context/interface files (`5,760 L`:
  `pea/context.py`, `lowering/context.py`, `lifting/lifter/context.py`, `lifting/rules.py`), replacing them with narrow
  downward-only `Abstract` capability DAGs (`paal/hir/lifting/capabilities/`, 10 lowering capabilities, 4 PEA
  capabilities), `LowerHooks` composition (deleting `RelocatingLowerer` subclassing), `LiftScopeStack.enter_callee` +
  `GraphMark` (deleting 17-field `LifterSnapshot`), and frozen config records (`Lowerer` `24->8`, `Lifter` `26->6`,
  `lift` `24->4`, `VaultRouter` `14->1`), expanding GC-disabled weakref proofs from `47 -> 136`.

### 5.21 `pyperformance` waves 1–3, portable wheel Vault + `cpu_caps`, pre-settling, and compiler costs (docs 134–137)

- **`pyperformance` profiling & Waves 1–3 (docs/134):** Added `x/ipsampler.c` + `x/pyperfprof.py` across 118
  sub-benchmarks (`0.676x` base / `0.661x` 180s settled) and landed three waves:
  - *Wave 1 (`Exp 1–7c`, 119-bench `0.676x -> 0.658x` / `0.648x` settled):* `__slots__` class-value planning, frameless
    soft-vs-hard deopt (`ptr(1)` vs `NULL`), `<genexpr>` `take_hints`/`BoolOf`/list-contains, hot-block refcount
    counting + `COMPACT_MAX_{BLOCKS,OPS}=160/400`, 2-digit `id()` dict keys + `log2 < 32` dicts + 3-probe sets +
    small-int `ll_contains_list_int`, `identity_ctor` + `Item` pure leaf + 3.15 constant slice, frameless `len`/non-ABC
    `IsSubclass`, and fixing false `observed=True` poisoning (`ForIter` `site_leaves` + split-dict iter + handler-only
    `Release(check_frame=False)`) & inner-loop `_MAX_NUMBER_LOCALS` priority (`btree` `0.63x`, `sympy_str` `0.68x`,
    `regex_compile` `0.73x`, `scimark_fft` `0.78x`, `hexiom` `0.80x`, `comprehensions` `0.81x`).
  - *Wave 2:* `L4p1` `sys.monitoring` hook bypass (`coverage` `-48%` deopts), `M3` live-updated mutable-global cells
    (`wn.live_refs` / `GlobalCell::ref`), `M1+M7b` `ObjectLock` + range-index `VirtualTuple` box elision (**`scimark_sor`
    `7.11 ms -> 500 us` = `0.0035x` under `strict`, `14.2x` faster!**), `M2` ARMv8.1 LSE `casalb` strictly inside
    `paal/{asm,qbe}/arm64/`, and `L3` self-accel-first QBE `sink_cold_spills`/`_reuse_slots_wide`/`_seed_copy_hints`
    (`-8.2%` Tier-2 self-accel).
  - *Wave 3 (`-15.7%` cumulative across 42-bench set `0.475x -> 0.409x`):* `M5` `frozenset`/set ops (`meteor_contest`
    `-18.4%` to `0.81x`), `M4` polymorphic `ATTR_CLASS` + overflowed dicts (`sqlglot_v2_optimize` `0.91x`, `btree`
    `0.40x`), `M6` `tuple`/`set`/`list`/`min`/`max` `<genexpr>` fusion (`nqueens` `-17.4%` to `0.81x`), `L1-Part B`
    cross-call unboxed `f64` & multi-return (`MULTI_TUPLE`/`MULTI_RECORD`) `[UB]` ABI (`L1-Part A` excluded), plus
    fixing a pre-existing `ll_set_and_len` TSan mutex paren bug.
- **Portable wheel-bundled Vault, `cpu_caps`, & 3-layer storage (docs/135):** Bumped Vault to `CACHE_FORMAT_VERSION =
  11` with first-class 64-bit `cpu_caps` (`paal/targets.py`: `baseline_cpu_caps`, `CPU_CAP_ARM64_LSE`, mixed-caps
  compaction, highest-caps ranking), relocatable `bool_ref` (removing `bool_delta`), canonical human-readable
  `epoch_manifest()` (`mtime`-immune stamped wheels, `sys.version`-banner-independent), 3-layer Vault routing (`Layer 1`
  read-only bundled + `Layer 2` `__pycache__/__paal__/11/` + `Layer 3` opt-in `shared_cache_dir`), `qualname`-filtered
  boot preload, and programmatic hot-set discovery & wheel bundling (`paal/hir/vault/bundle.py`, `make bundle-vault`,
  `make package`, `docker/wheel/Dockerfile`).
- **Self-accel prepack settling & Vault-loading-Vault (docs/136):** Added `ScalarConst` provenance through MIR/Vault
  (recovering `rega` and 29 mapped-immediate artifacts, lifting bundled share `64.55% -> 87.46%` -> `90.8%` with 95%
  call-count tail), two-pass pre-settling (`Wave A`/`B` + cumulative deopts), fixed despecialized root `CallKnown`
  frameless trap (`28,745 -> 0` deopts in `dom`), trained read-side Vault loading against two-layer stores (`8,461 -> 5`
  startup deopts), enforced `tls_self_no_enqueue` preloaded-compiler queue discipline (`adaptive_self=False` default,
  `0` late compiles after user idle), optimized `_Rega._seed`, `SparseBitIntSet._ior_sub_merge`, `_from_tree`, `_mask`,
  and 512-slot minimum portable subtype tables -> **`3.57x` QBE / `3.40x` stdlib compile CPU** (`2.46x / 2.55x` wall
  incl. install) in a `6.43 MiB` pack (`441` artifacts).
- **Compiler CPU, post-deopt-VM cold code, & QBE analyses (docs/137 + `6072c580..7dcb54bb`):** Measured 21.7x block /
  14.7x op expansion across HIR->MIR->CPY->QBE (`48.8%` QBE passes on preloaded stdlib, `43.8%` cold text led by
  release slow paths `28.1%` and `CheckBreaker` `17.0%`), cross-function `ins_memo` (`-29.3%` emit+finish), dead-only
  `mem.promote` & `231/480` unchanged `fill_cfg` calls, and designed explicit QBE `Analyses`, lazy entry allocs, direct
  MIR `Phi`s, fused release slow paths (`-5.1%` text), and observed-register sparse coldmap trampolines (`-1.9%` text)
  — followed immediately by commits `6072c580..7dcb54bb` landing `paal/qbe/analyses.py`, direct phis & lazy allocs,
  fused release slow paths, sparse coldmap reg saving, `ScalarConst` expansion, and `x/bench/apps/` (Django/FastAPI).

### 5.22 The tree today (as of docs/137)

| package | what it is | lines (tests) |
| --- | --- | --- |
| `paal/_rt` | modular C++20 runtime (17 `.cc`, 16 `.hh`; `arena` retired to `x/`): hooks, calls, `CodeMemory` pools, `reclaim`, `PaalStructMeta`, `deopt_vm` (inline-values), `gc` (single-STW `abandoned_os_list`), `words`, detaching `PyMutex rt_lock`, live global cells, `_co_instrumentation_version`, 11 `RT_HELPER`s (30 `get_helper_addrs` total) | 27,448 |
| `paal/pyops`, `paal/opinfo` | CPython 3.15.3t bytecode DSL extracted; opcode recipes over values | 9,174; 9,226 (397) |
| `paal/bytecode`, `paal/sites` | decoding (malformed oparg validation), `codeattrs`, `monitoring`, exception tables, shared site planners (`ClassMethodDescriptorType`) | 741 (318); 1,682 |
| `paal/cpy` | CPython 3.15t object protocol as MIR macros (`framesink.py`, refcounts, stackrefs) | 4,866 (1,063) |
| `paal/mir` | target-independent MIR builder (`ScalarConst`, direct `Phi`), peepholes, TSan/ASan passes, `cpu_caps` QBE driver | 6,217 (1,548) |
| `paal/qbe`, `paal/asm` | iterative pure-Python QBE SSA backend (`analyses.py`, `O.coldmap` sparse trampolines, ARMv8.1 LSE `casalb`, M5 `arm64`, aggregate ABI) & fast `amd64`/`arm64`/`rv64` assembler | 42,069 (7,569); 20,216 (2,787) |
| **`paal/llpy`** | pure-Python AST->MIR compiler (20 lib modules, `# cpy:` audited), **387** native stubs + **206** `@mir_inline` templates | 26,396 (1,657) |
| **`paal/hir`** | **default optimizing JIT engine** (280 non-test files, incl. `vault` 31,721 L & `matching` 10,348 L): `Abstract` capability DAGs (136 GC-disabled weakrefs), **204** ops, 26 AOT matchers, 15-pass opt / 4-pass Tier-1 pipelines, `memory_model='strict'` + `ObjectLock`, widened `[FL]`/`[UB]` (float + multi-return), CFG-wide PEA, v11 3-layer `.pvpack` Vault + `bundle.py` | 179,509 (57,062) |
| `paal/rote` | independent template-style baseline engine (0 imports of `paal/hir`, TSan-clean `tp_version_tag`) | 6,639 (3,764) |
| `paal/viz` | opt-in JIT trace recorder & zero-dep static HTML inspector (`viz.{html,css,mjs}`) | 2,468 (262) |
| `paal/gc` | strictly walled-off concurrent cycle collector (`paal/_rt/gc.cc`; `abandoned_os_list` + `AbandonedPolicy`, exact `set` deferred) | 1,325 (1,383) |
| `paal/tools`, `paal/utils` | `bench`/`bench_real`/`bench_pyperf`/`soak`; `pygen`, AOT `dataclasses` (18 packages, compact reprs, infix `|` + mypy plugin, `inline`/`Soa`/`Packed`), `collections`, 3.15t `reflect`/`inject`/`marshal` | 14,245 (2,003); 49,546 (17,588) |
| `paal/tests` | shared end-to-end JIT suite + expanded adaptive/session/OOM differential JIT fuzzer (`paal/tests/fuzz/`) | 39,258 |
| `x/` | measuring, `ipsampler.c`, `pyperfprof.py`, `bench/apps/` (Django/FastAPI), `asmbench`, `selfcompile`, `qemu-aarch64` (`x/a64/`) | — |

### 5.23 App perf, thin Vault, call/protocol specialization, and 6h stress (docs 138–143)

- **1-vCPU multi-worker settling & prepacked reloc workers (docs/138):** Diagnosed the 1-vCPU cross-thread ping-pong
  cliff (`111–336 ms` per lock hop, 7–8 hops/hit stalling `fastapi:asgi` `w=3` past `45.75 s` with `58.97 s` `load_s`);
  added bounded `try_clean_batch` Vault-hit draining on `paal-clean` (`64` hits / `0.15 s`), lazy `WorkerTextStage`
  spawn, `ScratchRunner._needs_drop` skip, lockless `ensure_cached_entry_stubs`, merged prepare/commit handoffs, and
  fixed `worker_main`'s `__main__` preload bug (`RelocWorkerClient` `2.09x` faster; 1-vCPU `w=3` settled in `17.73 s` /
  `12.17 s` prepacked with `100.1%` 30s work; 4-vCPU cold `--reloc-worker` `18.05 s`, `105.6%` 30s work).
- **App SIGPROF wins — quiet `OP_XCLOSE`, preload GC, `CallBound` coros, & `__getattr__` hooks (docs/139):** Extended
  `ll_close_sr_if_nofin`/`ll_close_unique_if_nofin`/`ll_close_func_if_nofin` to close GC-merged shared objects,
  finished coroutines, functions (`paal_func_watcher_mask`), `dict`/`str`/`bytes`/`int`/`float` subclasses,
  `method-wrapper`, `zip`, `_contextvars.Token`, and `list` (`<= 256`) quietly (`deopt_vm` `-84%` to `-86%`); isolated
  parallel `preload_modules` workers on scratch threads + `deps.finalize()` + `site_words.detach()` + 76 `no_gc=True`
  Vault schema dataclasses (`django:portal` `gc.collect()` `47.26 -> 31.13 ms`); enabled `CallBound(is_generator=True)`
  up to 24 params; and specialized `slot_tp_getattr_hook` types via probed `init_plans()` +
  `FieldPlanCheck.require_generic_getattr` (`fastapi:asgi` `1.243x -> 1.372x`, `django:portal` `1.056x -> 1.120x`).
- **Call-boundary allocation elimination (docs/140):** Added explicit-positional `**kw` `BUILD_TUPLE` virtualization
  (`forward3` `212–433x`), `ll_issubclass` tuple-ABC & `_SpecialGenericAlias` caching (`34.1x`, `0` deopts),
  `VirtualFunc`/`MakeFunction`/`OP_MAT_FUNC` non-escaping closure virtualization (`120–144x`), and generalized
  multi-stage `<genexpr>` fusion (0..4 tuple unroll, `ForIter(viter=VirtualDictIter)`, `itertools.chain` + dict-view
  elision, 1/2-arg `next`, `3.5–9.5x`).
- **`LOAD_SUPER_ATTR` / `ObjectGetAttr`, 3-arg `GetAttrDefault`, & thin Vault loader `lazy_compiler` (docs/141):** Added
  `plan_attr_site_ex` + `ObjectGetAttr` (`ll_object_getattribute_fast`) on custom-`__getattribute__` classes (Django
  `LazyObject`), `GetAttrDefault` (`ATTR_ABSENT` + lock-free `ll_load_dict_at_offset` for `@register.filter` function
  dicts, `django:template` `1.482x`), and thin `lazy_compiler` Vault boot (`entrymeta`, `deoptformat`,
  `profiling/tags`, `llpy/rtconsts`, lazy package `__getattr__`: `paal.install()` `~1,290 -> 261–274 ms`, **0** heavy
  compiler modules, `-86,841` GC objects, `-60 MiB` RSS, `2.2–4.7x` faster GC, `fastapi:asgi` cold idle `-26.7%` to
  `16.29 s`).
- **Protocol-entry `CallGetter`, plain `dict` subclasses, & frameless `vectorcall_entry` (docs/142):** Extended
  `CallGetter` with frameless dispatch + `result_kind` (`bool`/`bool_not`/`len`/`discard`/`push_null`) + `getattr_hook`
  (`HIR_GETATTR_HOOK` / `ll_getattr_hook_fallback`) across custom `__getattribute__`, `@property`, `__getitem__`,
  `__contains__`, `__setitem__`, and `__len__` (`lazy_attr_hit` `2.13x`, `custom_ga_only` `2.41x`); added plain
  `dict`-subclass `GuardVersionSet` + `Receivers` cold-miss promotion (`base_context_mixed` `3.00x`); and added
  hookless `vectorcall_entry` frameless dispatch for C callbacks (`0/1000` framed entries).
- **6-hour stress, soak, ASan+UBSan, & fuzz session (docs/143):** Expanded `paal/tests/fuzz/` (`+4` synthetic profiles,
  `+4` AST transforms, `+2` session polluters, `hir-reloc-worker` & `hir-relaxed` modes), ran full 111-module soaks,
  `2.03M` malformed bytecodes, `46/46` release+ASan OOM probes, live 4-layer ASan+UBSan (`0` reports), and `19,773`
  cross-arch self-compiles — finding & fixing **5 real bugs**: `deps_watch_global` UAF on partial `builtins` watch
  failure, `deps_watch_{type,func}` OOM UAFs, non-atomic `instance_dict_getter` / relaxed `is_generic_or_getattr_hook`
  loads, `JitRuntime._stop_event` permanent OOM shutdown deadlock (replaced with allocation-free `_StopSignal`), and
  frameless `CallGetter` missing caller frame on custom `__bool__`/`__index__`/`__del__` (fixed via inline fast paths
  + `HIR_FINISH_POST_LEAF`).

### 5.24 C11 `_rt` conversion, `paal/workers/`, 9h stress, and QBE/AOT C (`paal/tools/c`) (docs 144–146 + post-146)

- **C++20 -> C11 conversion of `paal/_rt` (docs/144):** Converted the entire runtime extension to GNU C11
  (`-std=gnu11`, zero `libstdc++`/`libgcc_s`, sole dynamic export `PyInit__rt`), replacing C++ features with
  `__attribute__((cleanup))` RAII (`raii.h`), typed `vec.h`/`htab.h`, intrusive treap + segregated free-bin
  `codememory.c`, POSIX `pthread_key_create` TLS destructors, C11 `<stdatomic.h>`, exception-free OOM propagation, and
  C11 `_Generic`/`_Static_assert` + `paal/tools/rt/gen.py` `_registry.c` codegen (`114/114` API parity, `30/30`
  helpers, 0 warnings on GCC & Clang Linux/Darwin-sim `-Wvla -Werror`).
- **Unified `paal/workers/`, fork quiescing, & release prepack defaults (`ca992d0d..fc840d05`):** Consolidated runtime
  threads (`CleanRunner`, `ScratchRunner`, `ThreadRpcWorker`), hardened subprocess RPC workers (`SubprocWorkerClient`,
  zero-poll `pidfd_open`/`kqueue` watchdog), checkout `WorkerPool`, cooperative `CompileCancelled`, and
  `os.register_at_fork` `PaalForkHook`; added portable immortality (`is_portably_immortal`), `-B` no-pyc Vault
  prepacks, and `self_accel='prepack'` default for stamped wheel releases.
- **9-hour stress, live ASan+UBSan, `-UNDEBUG`, & fuzz session (docs/145):** Hammered the brand-new C11 `_rt`,
  `paal/workers/`, jump tables/TLS, and `-B` Vault across 48-core full pytest (`5,504` passed), 111-module soaks, live
  4-layer ASan+UBSan (`1,893` tests + `168/168` OOM + `546` fuzz + `24`-mod soak, `0` ASan/UBSan reports),
  `PAAL_BUILD_DEBUG=1` (`-UNDEBUG`, `1,936` tests + `927` fuzz + `381` session steps, `0` C asserts), `5.88M` malformed
  bytecodes, `3,312` `--pass-oracle` cases, and `4` new cruelty profiles/transforms — finding & fixing **10 real bugs**:
  uninitialized `RetiredCompile` `SIGSEGV` in `py_set_unboxed_entry`, `sweep_code_cache_impl` OOM self-deadlock under
  `g_live_list_mutex`, `CodeMemory` heap-type refcount leak, `watches.c` `func_watcher`-before-STW race
  (`FuncInflightMod` ring), `CodeMemory((1<<64)-1)` integer overflow, `SubprocWorkerClient.close()` concurrent FD
  teardown, `call_map_ctor` exposed-`NULL` / unlocked-resize `SIGSEGV`/`SIGABRT` against `gc.get_objects()`, Linux
  post-`pthread_join` `/proc/self/task/<tid>` reap race before `os.fork()` (`wait_os_thread_reaped`), PEA stale
  spliced-callee `DecodedInstr` `KeyError` in `commitsnap.py`, and `Receivers`-only Vault reprofiling `IndexError` in
  `builtins.py`/`attrspecial.py` (plus atomic seqlock stores in `ll_resolve_method` and ASan depth scaling in
  `test_generator_chain_resume`).
- **Pure-Python AOT C (`paal/tools/c`) & QBE optimization rounds / reviews (docs/146):** Promoted `x/c` to
  `paal/tools/c/` (native C11+GNU preprocessor/parser/C-IR/ELF64 & Mach-O linkers, IR-level LTO building `paal/_rt` in
  `30.9 s` `1,545 -> 456` fns and all 204/204 TUs + 22/22 sharedmods of CPython 3.15.3/3.15.3t); landed Rounds 1–3
  (`AggType`/bottom-up/`always_inline` inlining, QBE `jmptab`, first-class `readtp`/`ctz`/`clz`, C-IR unrolling, hidden
  visibility + LTO), followed by two independent compiler reviews and Slices 1–4A + `jmptab`-scoped GVN:
  - *Slice 1 (11 P0 correctness fixes):* dead `ldar*`/volatile preservation in `rega`, ARM64 LSE non-`wzr`/`xzr` acquire
    dest, `mem.promote` `loadsw`/`loaduw` extension, `load.py` `_load` `+ sl.off`, per-SP-change ARM64 CFA rows,
    volatile-vs-relaxed separation, exact integer 64-bit `/` & `%` folding, `bswap16`/`__builtin_frame_address(0)`,
    fail-closed `__int128` & Linux `long double` ABI checks.
  - *Slice 2 (shared QBE wins):* amd64 `movl $0; setcc` false-dep fix (`list_walk` `2.75x`), GVN compare/ext algebra
    (`unlikely()` `12 -> 2` insns), `ifconvert` branch-only veto + range collapse, `branch_targets` loop polarity,
    no-live-cloning `gcm._sinkref`, amd64 RMW folding (`xaddm`..`xxorm`), `_MAX_DEF_STEPS = 256` `load_opt` cap.
  - *Slice 3 (C lowering & bit ops):* `bswap`/`popcnt`/`rotl`/`rotr` + `CPU_CAP_AMD64_POPCNT` + GVN rotate recognition
    (`_chacha20.s` `-53%`), pow2/32-bit magic const div & `2^k±1` mul, `_MAX_INLINE_BLIT = 128` loop fallback,
    `.unlikely` hint, `<= 64B` `memcpy`/`memmove`/`memset`/`memcmp` + `ZeroMem` `memset`/8B-loop (`31.3x`),
    shift+inverse-mul pointer diff (`3.82x`), `_Noreturn`->`hlt`+`.cold`, single-site `static` inlining,
    `LoopRotatePass`.
  - *Slice 4A & CPython re-profile:* GVN compact `_IntFact` known-bits/intervals (`known_bits_guards` `1.63x`), shared
    `plan_tail_duplication` for tiny `ret0` & `jmptab` blocks (`computed_goto_vm` `1.71x`), unreachable `jmptab` bounds
    elision, and `jmptab`-scoped GVN (`0` JIT/golden diffs, unlocking `258`/`260` per-opcode dispatch tails in
    `_PyEval_EvalFrameDefault`) -> CPython geomean vs `gcc -O3` dropped **`2.97x -> 1.21x` GIL / `3.07x -> 1.19x` FT**
    (`startup` `0.95x/0.98x`, `dict_120k` `0.95x/0.98x`, pure-C `1.13x/1.09x`).
- **Post-146 package decompositions (`f15af89b..d19e6116`):** Split `paal/_rt/gc.c` into 5 modules (`gc`, `gc_mark`,
  `gc_probes`, `gc_snapshot`, `gc_verify`) and renamed `deopt_vm.c -> hir_deopt_vm.c`; decomposed `paal/hir`
  (`genexpr/`, `deoptspliced`/`deoptvirtuals`, `resumeframes`/`resumereplay`, `runtime/{packaging,waitqueues,warmup}`);
  reorganized `paal/qbe` into `ir/`, `frontend/`, `analysis/`, `opt/` (`gvn/`), `regalloc/` (`rega/`, `spill/`,
  `stack/`), `emit/`, `arch/{amd64,arm64,rv64}`, `lite/`; and reorganized `paal/asm` into `arch/{amd64,arm64}` +
  `lite/`.

### 5.25 The tree today (as of docs/146)

| package | what it is | lines (tests) |
| --- | --- | --- |
| `paal/_rt` | modular **GNU C11** runtime (22 `.c`, 19 `.h` incl. `_registry.c` & 5 `gc*.c` modules; zero `libstdc++`, sole export `PyInit__rt`): hooks, calls, treap `CodeMemory` pools, `reclaim`, `PaalStructMeta`, `hir_deopt_vm`, `gc*`, `words`, `raii.h`/`vec.h`/`htab.h`, `FuncInflightMod`, `plan_attr_site_ex`, 11 `RT_HELPER`s in `helpers.c` (30 total) | 32,989 |
| `paal/pyops`, `paal/opinfo` | CPython 3.15.3t bytecode DSL extracted; opcode recipes over values | 9,174; 9,226 (397) |
| `paal/bytecode`, `paal/sites` | decoding (malformed oparg validation), `codeattrs`, `monitoring`, exception tables, shared site planners | 741 (318); 1,682 |
| `paal/cpy` | CPython 3.15t object protocol as MIR macros (`framesink.py`, refcounts, stackrefs) | 4,905 (1,063) |
| `paal/mir` | target-independent MIR builder (`ScalarConst`, direct `Phi`), peepholes, TSan/ASan passes, `cpu_caps` QBE driver | 6,529 (1,917) |
| `paal/qbe`, `paal/asm` | reorganized pure-Python QBE SSA backend (`ir/`, `opt/`/`gvn/`, `regalloc/`, `emit/`, `arch/{amd64,arm64,rv64}`, `lite/`: `jmptab`, `readtp`, `ctz`/`clz`/`bswap`/`popcnt`/`rot*`, `.unlikely`, tail dup) & `arch/{amd64,arm64}` + `lite/` assembler/ELF/Mach-O toolbox | 49,076 (9,929); 24,342 (3,022) |
| **`paal/llpy`** | pure-Python AST->MIR compiler (19 lib modules, `# cpy:` audited, zero-compiler `rtconsts.py`), **398** native stubs + **215** `@mir_inline` templates | 28,399 (1,722) |
| **`paal/hir`** | **default optimizing JIT engine** (305 non-test files, incl. `vault` 33,922 L & `matching` 10,553 L): `Abstract` capability DAGs, **208** ops, 26 AOT matchers, `CallGetter` protocol dispatch, `VirtualFunc`, `ObjectGetAttr`/`GetAttrDefault`, multi-stage `genexpr/`, plain `dict`-subclass `GuardVersionSet`, thin `lazy_compiler` v11 `.pvpack` Vault | 186,647 (62,912) |
| `paal/workers` | unified runtime worker infrastructure (`CleanRunner`, `ScratchRunner`, `ThreadRpcWorker`, `SubprocWorkerClient`, `WorkerPool`, `PaalForkHook` + Linux `/proc/self/task` reap wait) | 2,247 (882) |
| `paal/rote` | independent template-style baseline engine (0 imports of `paal/hir`, TSan-clean `tp_version_tag`) | 6,655 (3,765) |
| `paal/viz` | opt-in JIT trace recorder & zero-dep static HTML inspector (`viz.{html,css,mjs}`) | 2,472 (263) |
| `paal/gc` | strictly walled-off concurrent cycle collector (`paal/_rt/gc*.c`; `abandoned_os_list` + `AbandonedPolicy`, exact `set` deferred) | 1,325 (1,383) |
| `paal/tools/c` | pure-Python C11+GNU compiler (preprocessor, parser, C-IR optimizer + unroll/rotate/IR-LTO) & ELF64/Mach-O linkers on `paal/qbe` + `paal/asm` | 38,348 (8,723) |
| `paal/tools` *(excl. `c`)*, `paal/utils` | `bench`/`bench_real`/`bench_pyperf`/`soak`/`rt/gen.py`; `pygen`, AOT `dataclasses` (21 packages), `collections`, 3.15t `reflect`/`inject`/`marshal` | 15,950 (2,597); 51,000 (18,481) |
| `paal/tests` | shared end-to-end JIT suite + expanded adaptive/session/OOM differential JIT fuzzer (`paal/tests/fuzz/`) | 42,276 |
| `x/` | measuring, `ipsampler.c`, `pyperfprof.py`, `bench/apps/` (Django/FastAPI), `llpy2/`, `asmbench`, `selfcompile`, `qemu-aarch64` (`x/a64/`) | — |


## 6. Where it stands and where it is going

### 6.1 `paal/hir` as built

Read `paal/hir/__init__.py` and the header of `paal/hir/lifting/lifter.py` for the map. The full design from docs/73 is
now substantially implemented:

- **Graph (`ir/`):** flat CFG of typed SSA blocks (`ops.py`, `graphs.py`, `states.py`, `reps.py`: `ref`, 59-bit `int`,
  `float`, `bool`, plus virtual values). Explicit `Box*`/`Unbox*` conversions, `FrameState` with `CalleeFrame` parent
  chains, verifier (`verifying.py`), and printer (`printing.py`).
- **Lifting & inlining (`lifting/`):** RPO bytecode lifting (`lifter.py`) with pluggable rule families (`attributes`,
  `calls`, `builtins`, `leaves`), `plans.py`, and `inlining.py` (`Inliner`): non-pure CFG/loop splicing, closure and
  comprehension splicing, constructor & dunder splicing, `*args`/`**kwargs` wrapper splicing, zero-alloc sync `await`
  splicing, pure `sum`/`any`/`all` genexpr fusion, and 2–4-way dynamic `Callees` + 2–6-way `Receivers` PICs.
- **11-step optimization pipeline (`passes/pipelines.py`):**
  `FoldConstants -> SimplifyCfg -> OptimizeRefcounts -> EliminateGuards -> ForwardLoads -> EscapeAnalysis ->
  OptimizeRefcounts -> EliminateGuards -> HoistInvariants -> FoldConstants -> SimplifyCfg`.
  Includes B2 write-through loop-carried scalar field caching (`hoisting.py`), B3 `VirtualRecord`/`AllocInstance` +
  virtual tuple/slice/range/seq/enum/dict iterators (`escape.py`), dominator-tree guard/load CSE, and per-slot
  `NO_FINALIZER` refcount elision & cold `Dup` sinking (`refcounts.py`).
- **Lowering (`lowering/`):** `mirlowering.py`, `generic.py`, `entries.py` (shared direct & `SEND` stubs),
  `frameless.py` (`fast_frameless_entry` up to 7 args + framed->frameless auto-chaining + cold frame reconstruction),
  `resuming.py` (`CalleeResumer`), `deps.py` (watcher-driven `DepSet` / `PaalDepBlock`), `loops.py`, `ends.py`, and
  inline `paal/llpy` fast-path emission (`emit_inline`) + `paal_st_head` lock-free paths + per-thread float/int
  freelists.
- **Profiling & tiers (`profiling/`, `runtime/`):** policy table (`tiers.py`), 4 modular `Probe` kinds (`operand_types`,
  `receivers`, `callees`, `executions`), `InterpreterHints`, separate cold `miss_store` for zero-probe instant PIC
  expansion, `BIG_INT` wide-int promotion, unprofiled-callee holdback + event-driven retier, and `paal/pool.py`
  clean-heap compiler pool.
- **Opt-in subsystems:** `paal/hir/vault/` (relocatable disk cache for compiled functions, frameless entries, and all
  `paal/llpy` stubs) and `paal/viz/` (black-box `JitTrace` recorder + self-contained HTML report). Neither is ever
  imported eagerly by `paal`.
- **Post-docs/99 additions to `paal/hir` (docs/100–120):**
  - **IR & Matching:** 196 concrete ops with dense `OP_ID` + `OpTraits` (`ir/optraits.py`), 26 AOT-compiled Maranget
    pattern matchers (`matching/`, `_matchers_*.py`), and `struct` ops (`ir/structs.py`).
  - **15-step optimization pipeline (`passes/pipelines.py`):**
    `FoldConstants -> SimplifyCfg -> OptimizeRefcounts -> EliminateGuards -> ForwardLoads -> EscapeAnalysis ->
    FoldConstants -> SimplifyCfg -> ForwardLoads -> OptimizeRefcounts(borrow_tuples=True) -> EliminateGuards ->
    HoistInvariants -> AnalyzeIntRanges -> FoldConstants -> SimplifyCfg`.
    `EscapeAnalysis` (`passes/escape/pea/`) is now unified CFG-wide partial escape analysis with `AllocDesc`,
    `RecordDesc`, `TupleDesc`, `ListDesc`/`VirtualList`, `DictDesc`/`VirtualDict`, nullable virtuals, and cold-branch
    edge sinking; `HoistInvariants` includes clobber-aware `ArrayCache`, `array.array`/`bytearray` lock elision, and
    loop scalar local box elision; `AnalyzeIntRanges` eliminates overflow/bounds checks via dominator intervals.
  - **Lowering, Entries, & Deopt Mini-VM:** `fast_frameless_entry` (`[FL]`, capped at 48 KB / 128 blocks / 48 locals),
    typed unboxed-int frameless ABI (`[UB]`), callsite `exact` static-type specialization in `llpy` `emit_inline`, and
    `DeoptEmitter` (`lowering/deoptemit.py`) lowering all 6 cold-exit families to QBE `O.coldmap` stackmaps + compact
    `PDVM` v2 bytecode interpreted by `paal/_rt/deopt_vm.cc`.
  - **Profiling, Hygiene, & Debug:** 6 modular `Probe` kinds (`branches`, `callees`, `empty_dicts`, `executions`,
    `operand_types`, `receivers`), non-GC C++ `ProfileStore`/`RawWords`, acyclic downward-only DAGs (`LiftContext`,
    `_LowerContext`, `PeaContext`; 0 functions `>= 8 KB`, zero `dispose()` cycle hacks), `InstallConfig` /
    `CodeReclaimConfig` / `DebugConfig(sync=True)`, and opt-in `self_accel=True`.
- **Post-docs/121 additions to `paal/hir` (docs/122–137):**
  - **Capability DAGs & Hygiene:** Decomposed all god-contexts into narrow downward-only `Abstract` capabilities
    (`lifting/capabilities/`, 10 lowering capabilities, 4 PEA capabilities), `LowerHooks` composition,
    `LiftScopeStack.enter_callee` + `GraphMark`, and frozen config records (`136` GC-disabled weakref proofs, `204` IR
    ops, lean 4-pass `first_tier_passes()`, `DEFAULT_MAX_BYTECODE_BYTES = 12288`, `StormPolicy.max_opt_compiles = 12`
    + local-class sibling cascade).
  - **Soundness & Execution Wins:** Default `memory_model='strict'` (`OpTraits.HEAP_FREE`) with `ObjectLock` loop
    hoisting + `VirtualTuple` range-index box elision, QSBR `UnpackList` + loop-hoisted `ArrayBuf('list')` locking,
    widened `[FL]` allowlist (`96 KB` cap, soft-vs-hard deopt), `[UB]` unboxed `f64` & `MULTI_TUPLE`/`MULTI_RECORD`
    returns (`L1-Part B`), inline-values `VirtualRecord` in `deopt_vm` + `BuildTuple@Contains` + wider PEA across
    spliced constructors/`Resumed` cuts, zero-overhead caught exceptions, lock-free `_co_instrumentation_version`
    monitoring, native hookless generators, live mutable-global cells, expanded `<genexpr>` fusion (`tuple`/`set`/
    `list`/`min`/`max`), `IntMask` narrow `big_ints`, and `ClassMethodDescriptorType` planning.
  - **Portable 3-Layer LSM Vault (`paal/hir/vault/`, v11):** `.pvpack` `zstd` LSM packfiles routed to
    `<root_pkg>/__pycache__/__paal__/11/` with non-blocking `flock` compaction & live `.py`/`.pyc` GC, 3-layer storage
    (wheel-bundled R/O + local `__pycache__` + opt-in `shared_cache_dir`), first-class `cpu_caps` (ARMv8.1 LSE
    `casalb`), `ScalarConst` provenance, relocatable `bool_ref`, `ClassAttrCheck` MRO validation, canonical
    `epoch_manifest()`, and `bundle.py` hot-set discovery + two-pass pre-settling (`adaptive_self=False` default when
    preloaded).
- **Post-docs/137 additions to `paal/hir` (docs/138–145):**
  - **Call-Boundary & Protocol Specialization:** `VirtualFunc`/`MakeFunction`/`OP_MAT_FUNC` non-escaping closure
    virtualization, explicit-positional `**kw` `VirtualTuple`, generalized multi-stage `<genexpr>` fusion
    (`ForIter(viter=VirtualDictIter)`, `itertools.chain` + dict-view elision, 1/2-arg `next`, compensated float `sum`),
    `ObjectGetAttr` (`LOAD_SUPER_ATTR` / `object.__getattribute__`), `GetAttrDefault` (`ATTR_ABSENT` + lock-free
    `ll_load_dict_at_offset`), `slot_tp_getattr_hook` specialization, unified frameless `CallGetter` protocol dispatch
    (`__getattribute__` + `HIR_GETATTR_HOOK`, `@property`, `__getitem__`, `__contains__`, `__setitem__`, `__len__`,
    `HIR_FINISH_POST_LEAF`), plain `dict`-subclass `GuardVersionSet` + cold-miss promotion, 24-param
    `CallBound(is_generator=True)`, quiet `OP_XCLOSE` deallocs (`ll_close_func_if_nofin`, finished coros, subclasses,
    `list <= 256`), and hookless `vectorcall_entry` frameless C-callback dispatch (`208` IR ops total).
  - **Thin Vault, Multi-Worker Settling, & Workers (`paal/hir/vault/`, `paal/workers/`):** Bounded `try_clean_batch`
    clean-heap Vault-hit draining (fixing the 1-vCPU multi-worker cliff), prepacked `--reloc-worker` subprocesses, thin
    `lazy_compiler` loader (`entrymeta`, `deoptformat`, `profiling/tags`, `llpy/rtconsts`, `qbe/lite`, `asm/lite`, 76
    `no_gc=True` schema dataclasses, scratch-isolated parallel `preload_modules`, `is_portably_immortal` + `-B` no-pyc
    support), `self_accel='prepack'` default in stamped wheel releases, and unified `paal/workers/` with
    `PaalForkHook`.

### 6.2 What hardware profiling showed is left (docs/97, 99)

Compiled PAAL code already stays native ~99% of the time (`ceval` is 0.0–2.8% of cycles across 22 workloads). The
remaining gap to V8/HotSpot breaks into four concrete buckets:

1. **CPython C-API + allocator/GC + `--enable-shared` `__tls_get_addr` (35–70% of cycles):** every C-API call pays
   `__tls_get_addr` and GC-tracked allocations inflate cyclic GC heap scans. Continuing to move hot string/dict/parsing
   fast paths into `paal/llpy` (where `tstate` is already pinned in a register) and eliminating temporary allocations
   (virtual list/tuple builders for comprehensions/literals) directly attacks this.
2. **Remaining eager frames & generator allocations:** functions with `> 7` args, defaults, varargs, or `try`/`except`
   still push physical frames, and suspended generators/coroutines still allocate `PyGenObject` via
   `_PyObject_GC_NewVar`.
3. **Heap-object boxing in OOP/numeric loops:** unboxed hidden-class fields and homogeneous unboxed list strategies
   would close much of the remaining gap on `nbody`/`raytrace`/`deltablue`/`richards`/`scimark` — parked unless the
   owner opts to depart from strictly heap-neutral object layouts.
4. **Docs/99 follow-ups:** diagnose minor regressions (`scimark_*`, `gc_traversal`, startup, `glue2:await_chain` &
   `str_methods` `direct` vs `hir` gaps), stabilize the 2 `qemu-aarch64` vault test assertions, and eventually connect
   `paal/hir/vault` + live self-acceleration once cold start beats CPython end-to-end.

### 6.3 Next up: CPython 3.15.2t upgrade (`docs/100`)

~~The immediate work starting after this compaction is **`docs/100-cpython-3.15.2-upgrade.md`**: upgrading the
pinned CPython target from **3.14.10t** to **3.15.2t** (2-slot virtual iterators, `RESUME` cache word & `<genexpr>`
prologue, 12 `LOAD_COMMON_CONSTANT` entries, `PyFrameState` + `generator_return_kind` + atomic CAS, `_PyStackRef`
`Py_TAG_BITS=3` / `NULL=1`, 16-byte `_Py_LocalMonitors`, critical-section `tstate` arg, PEP 810 lazy imports, PEP 814
`frozendict`, PEP 661 `sentinel`, `_Py_AFTER_ITEMS` slots, `_PY_NSMALLPOSINTS=1025`). Read doc 100 in full before
touching any 3.15 upgrade phase.~~ This has been completed and the current cpython version is now **3.15.3t**.

### 6.4 Open decisions / parked items

- **Live runtime self-acceleration:** remains off by default until `paal/hir/vault` + pre-warmed stubs make cold start
  + steady compile time win together.
- **`paal/hir/vault/` and `paal/viz/`:** parked and strictly opt-in (off by default, zero eager imports).
- **Hookless as default & async under hookless:** generators/coroutines run in the interpreter under `hookless=True`
  (only the eval-frame hook sees generator resumes); changing the default is the owner's call.
- **Hidden-class unboxed fields / homogeneous list strategies:** high-ROI future option from docs/97, parked pending
  owner decision (current policy stays heap-neutral).
- **Watcher STW as a per-program knob** (designed docs/74 §9, not built).
- **Code reclamation & eviction defaults (`CodeReclaimConfig`, docs/118):** Stage 2 background reaping
  (`reclaim_code=False`) and Stage 3 eviction/hard-cap (`max_code_bytes=0`) are built and verified, but remain **off by
  default** pending long-term default policy and real Apple Silicon `MAP_JIT` verification.
- **`paal/gc/` rollout (docs/121):** Strictly walled-off internal package; never imported eagerly by `paal`, no public
  `paal` GC API yet.
- **`dc.Soa[T]` & next-gen containers (`docs/109`, `112`):** `dc.Soa[T]` is implemented and tested, unplugged from QBE
  `Tmp`/`Ins`; wiring `PackedByteArrayVec` / `FlatSoa` / sentinel `__replace__` into `paal/utils/dataclasses/` is
  parked.
- **`astvm` default exclusion (`docs/112`):** Excluded from default `bench_real` sweep (~19 min QBE compile time on
  13 KB AST dispatchers); still runnable directly via `bench real astvm`.
- **Portable Vault & `self_accel` defaults (`docs/126`, `135`, `136`):** Both `vault=None` and `self_accel=False` stay
  opt-in by default (`adaptive_self=False` when `preload_self=True` loads bundled compiler code); enabling bundled Vault
  + self-accel by default is the owner's call.
- **`L1-Part A` escaping unboxed fields / in-place unique float overwrite (`docs/134`):** `L1-Part B` (return-value
  scalar replacement) landed; escaping object layout changes and unique-float in-place mutation remain parked under the
  heap-neutral policy pending owner decision.
- **Cross-OS / cross-arch wheel bundling (`docs/135` §7.1):** Native CI runners vs fail-closed same-OS layout-hash
  check vs `TargetLayouts` injection (currently built natively per target platform).
- **`self_accel` under `_testcapi.set_nomemory()` (`docs/127`) & `coverage` L4 Part 2 (`docs/134`):** Self-compiled
  compiler code hitting injected OOM during boxing triggers PAAL's fatal OOM guard rather than Python `MemoryError`;
  `coverage` Part 1 hook bypass landed while full JIT-speed inline `LINE`/`BRANCH` monitoring (L4 Part 2) remains
  unbuilt.
- **Installed-release vs dev-checkout Vault defaults (`docs/138`, `141`):** Stamped wheel releases now default to
  `self_accel='prepack'` + frozen read-only bundled Vault + `use_reloc_worker=True` + `lazy_compiler=True`; unstamped
  dev checkouts intentionally stay on `self_accel='off'` and `vault=None` ("hard mode").
- **Bounded `@lru_cache` custom-key inlining (`docs/142`) & leaf frame-pointer omission (`docs/146`):** Custom-key
  `@lru_cache` inlining was deferred to avoid coupling to private `_functools` C layout; leaf frame-pointer omission
  was intentionally skipped (`CompileConfig.frame_pointer=True` matches CPython's convention).
- **Live 3-layer TSan CPython & container seccomp (`docs/143`, `145`):** No `3.15.3t-tsan` binary is installed on the
  host and Linux container seccomp blocks `personality(ADDR_NO_RANDOMIZE)` for `libtsan`; testing standalone C11 TSan +
  live 3-layer TSan requires an unrestricted Linux/macOS host.
- **Upstream CPython 3.15.3t `LIST_APPEND` vs `gc.get_objects()` & single `gw34` `test_global_watch` crash
  (`docs/145`):** Pure-CPython 3.15.3t-asan aborts in `ensure_shared_on_resize` when a background thread runs a
  listcomp during `gc.get_objects()`; a single non-reproducing `SIGSEGV` in `test_threads_rebinding_under_readers`
  under 48-core load (`230+` clean targeted/ASan/reclaim replays) remains worth watching for a core dump.
- **ASan `test_s5_compact_straight_line` byte budget, `refcount_probe` Tier-2 pinning, & hookless `test_dataclasses`
  `typing` import (`docs/145`):** Minor test/harness adjustments noted for discussion.

### 6.5 Current frontiers (post-docs/121)

1. **Concurrent cycle collection (`docs/121` Layers 3–4):** Recommended next order is **Layer 4a + 4b** (parallel STW #2
   `SweepPool` of `<= 8` non-Python C++ threads + O(1) inline `op->ob_tid` candidate verification eliminating
   `PtrIndexTable`, targeting `< 8 ms` STW on 3.92M ASTs / `4–6x` vs stock on `bench_real`), then **Layer 3**
   (background `paal-gc` daemon with `young.count` adaptive trigger, yield backoff, and cooperative duty-cycle pacing),
   then optional **Layer 4c** (3-level lock-free radix `MarkBitmap` + chunked work-stealing parallel mark).
2. **Cold-code reduction follow-ups (`docs/114`):** Preserve-all cold-call convention (or caller-saved restore inside
   resuming `O.coldmap` trampolines) to shrink `inbody_op_slow` (2.97 MB) and `cpy_refcount_slow` (1.83 MB), plus
   process-wide shared `coldmap_tramp` stubs for non-Vault code.
3. **Real Apple Silicon (`arm64` macOS/M4) verification:** Verify 3.15.3t, `MAP_JIT` + hardware W^X, 16K pages, weak
   memory ordering, and `O.coldmap` / `deopt_vm` / `paal/gc` on real Darwin hardware.
4. **Live self-acceleration + Vault cold-start & `hir/` opt-in (`docs/111`, `113`, `116–117`):** Now that `paal/hir`
   has 0 functions `>= 8 KB` and 26 AOT matchers, evaluate extending `self_accel` prefixes beyond `('qbe', 'asm', 'cpy',
   'mir')` and pairing with Vault pre-warmed caches; also investigate `qbe/{amd64,arm64}/asmemit.py` and `arm64/pair.py`
   (75–85% of remaining direct QBE `emit+fin` time, `docs/108-paal-asm`).
5. **Remaining workload & `pyperformance` gaps (`docs/101`, `102`, `105`, `112`):** Gate `Branches` probe off under
   `sys.monitoring`/`observed` (`coverage` regression), gate 48–128 KB secondary frameless builds on runtime call
   hotness (`richards`/`raytrace`), fuse `<genexpr>` into `any`/`all`/`''.join`/`tuple`, and attack `deltablue` /
   `crypto_pyaes` / `astvm` QBE compile time.
6. **Compiler throughput & post-deopt-VM cold code (`docs/137`):** Complete and validate the post-`137` QBE `Analyses`,
   lazy allocs, direct MIR `Phi`s, fused release slow paths, and observed-register sparse coldmap trampolines; then
   evaluate preserve-most private calling conventions for hot returning helpers, compact `CheckBreaker`/exception-pad
   descriptors, batch-owned cross-function `ins_memo`, wider SSA producer promises, and native MIR->QBE pass timing
   decoupled from `Builder` record reading.
7. **Producer-consumer generator pipeline fusion & pooled coroutines (`docs/134` L2):** Generalize `<genexpr>` fusion
   to `for x in gen(args):` producer-consumer chains (`genshi_xml`/`genshi_text`/`sqlglot_v2`) and defer coroutine GC
   tracking until first suspension (`async_tree_*`, `fastapi_http`).
8. **Remaining `pyperformance` & real-app hot spots (`docs/127`, `134`):** Evaluate `L1-Part A` / binary-dunder `[UB]`
   dispatch (`float`, `chaos`, `raytrace`), read-only list lock elision (`crypto_pyaes`), general Python `__new__`
   splicing (`dc.Packed` `[FL]` on `bench_dc_next`), and realistic Django/FastAPI profiling (`x/bench/apps/`).
9. **Real Apple Silicon (`arm64` M4) verification & portable wheel CI (`docs/132`, `134`, `135`):** Verify ARMv8.1 LSE
   `casalb`, M5 codegen, `MAP_JIT`, and `darwin/arm64` bundled wheels on real M4 hardware alongside `paal/gc` Layers
   4a/4b/3.
10. **Remaining app-perf frontiers (`docs/139`, `141`):** Reduce `__tls_get_addr` (`2.9%` in Django/FastAPI) via
    `tstate`-anchored or `initial-exec` TLS fetches in C11 `paal/_rt`; make the ~16–24 dynamic app closures on
    `django:portal`/`fastapi:asgi` restart cacheable (or compile small restart misses out-of-process) so warm restarts
    keep the thin `-87k` GC footprint without triggering `_ensure_compiler_loaded()`.
11. **QBE & `paal/tools/c` Slice 4B–4E backlog (`docs/146`):** Land Slice 4B (index-aware `base + index * scale +
    offset` aliasing, `fill_loop` before repaired `load_opt` after auditing MIR `atomic='relaxed'` loads, bounded
    block-local backward DSE, AOT-only 2nd mem/GVN/GCM round), Slice 4C (`const`/`pure`/`malloc` call effects & C
    `distinct_syms`), Slice 4D (`<= 8B` integer/pointer aggregate frontend scalarization & optional post-`abi1` 16B
    cleanup), and optional Slice 4E (`umulh`/`smulh`, `tailcall` for `--with-tail-call-interp`, post-RA copy
    forwarding, ARM64 NEON `cnt` for `O.popcnt`).
12. **Real Apple Silicon (`arm64` M4) & unrestricted TSan verification (`docs/144`, `145`, `146`):** Run C11
    `paal/_rt`, `paal/workers/` fork quiescing, ARM64 LSE non-`wzr` acquire RMWs + async `.eh_frame` CFA rows, and
    `paal/tools/c` Mach-O linking on real macOS M4 hardware, plus live 3-layer TSan on an unrestricted host.


## 7. What was tried and dropped, and what it taught

Every item: what was done, what happened, and the rule it left. If a plan resembles the left-hand side of one of these,
stop and re-read it.

### 7.1 Directions abandoned or shown neutral/worse

1. **Optimizing while lowering (`paal/baseline`, deleted docs/91).** One 6,000-line single-pass bytecode-to-MIR lowering
   grew five overlapping, non-composing partial reinventions of SSA (virtual stack, loop carry, float/int locals, inline
   scratch frame, slot forwarding). **Rule: optimizations are passes over the typed SSA graph or typed instructions with
   frame states, never new modes of a lowering.**
2. **Purity, extended one shape at a time (docs/40–77).** Re-running the whole call on guard miss forced purity,
   refusing 50–86% of calls. **Rule: never add purity special cases; use `CalleeFrame` + lazy callee frames / frameless
   deopt reconstruction.**
3. **"Cheap real frames" on the fast path of inlined bodies (docs/71, 76).** Rejected by the owner (2026-11-18): no
   physical frames on the fast path of an inlined call, ever.
4. **Python-compiled baseline tiers as speed tiers (`baseline`, `rote`, docs/66–70).** Unrolling removes dispatch (~1/3)
   while multiplying code size 35–40x, losing to PGO+LTO CPython by 2–26% on real code. **Rule: do not tune `rote` for
   speed; keep it clean and independent as reference.**
5. **Isolating the compiler from the program (docs/75).** An import hook giving the compiler private builtins was
   removed the same day on the owner's order. **Rule: never add import hooks or harden against `builtins.len` patching;
   skip misbehaving tests.**
6. **Searching the heap (docs/63).** `gc.get_referrers` / class walks caused 25% STW pauses on large heaps. **Rule:
   running code hands the compiler what it needs at cold moments.**
7. **Per-function direct-entry boilerplate & inline call-site checks (docs/80–81).** Saved instructions yet regressed
   `http_ping` **+5%** from +833 executed 64B cache lines. **Rule: put shared dispatch checks in shared stubs; keep
   inline hot paths compact and fall-through.** (Register-passing `fast_frameless_entry` in docs/97 later won cleanly
   because it eliminates the frame itself.)
8. **Unconditional call-out splicing (docs/88).** Bloated `http_ping` by +231 KB and regressed wall time to `1.076x`.
   **Rule: gate call-out splicing (`MAX_UNCONDITIONAL_CALLOUTS=0`, keep cold never-executed sites as `Leave`).**
9. **AMD64 per-function `.text` literal pooling (docs/85).** Cut I-cache lines 5% yet slowed Zen 2 **+1.7–2.5%** from
   L1D/D-TLB pressure across 350 `.text` pages + load-to-branch latency. Reverted on amd64 — while **ARM64** PC-relative
   literal pooling was a huge win (-16.8% code). **Rule: measure amd64 and arm64 separately.**
10. **Cold C-call diamonds on hot straight-line ops (docs/95).** Unconditional managed-dict fallback diamonds and
    routing non-compact-proven `(int, int)` compares to `IntCompareObj` destroyed QBE register allocation (QBE treats
    any reachable call as clobbering all caller-saved registers), regressing QBE `amd64` `0.705x -> 0.813x` and bloating
    `rega._doblk` to 738 KB. **Rule: keep straight-line hot ops call-free; gate slow fallbacks on overflow or storm
    promotion.**
11. **Naive virtual `*args`/`**kwargs` splicing across call-outs without lazy frames (docs/87).** Solved cleanly once
    lazy callee frames landed (docs/88–89).
12. **Growing C++ helpers in `_rt/helpers.cc` (docs/96–97).** 161 of 190 `H(...)` helpers moved to pure-Python
    `paal/llpy/` (-73% C++ lines), which *also* improved speed by enabling `@mir_inline` MIR inlining and zero
    `__tls_get_addr`.
13. **`re.Pattern.sub(fn, ...)` in `paal/llpy` (docs/99).** Measured 1.53x slower than CPython's stack-allocated
    `_sre.c` `pattern_subx`; reverted cleanly.
14. **Other things measured and found neutral or harmful:** C build of QBE (violates only-native-is-`_rt`); git
    branches; code size alone as request-time bottleneck (docs/56); LTO over runtime call layers (45); zero spill cost
    for cold blocks (67, 69); Belady spilling / scratch-first reg order (85); merging runtime call functions (72);
    unconditional `stack.reuse_slots` skip under `fast=True` (overflowed 8 MB C stack on 5,000-deep generators, 98);
    eager `import paal` in `pyperformance` `sitecustomize.py` (distorted `ceval` GC benchmarks, 94).
15. **`dc.Soa[T]` on QBE `Tmp`/`Ins` (docs/109).** Regressed QBE 43-jitcase by ~+1.0 s (`2.865 -> 3.877 s`), bloated
    `.text` +43% (`16.1 -> 23.0 MB`), and nearly doubled warmup: `Blk.ins` averages ~4 items so 6-column `array.array`
    indirection lost to already-contiguous 56B arena POD `Ins`. Unplugged from QBE while keeping `dc.Soa` + all general
    `ArrayCache`/escape/load wins (**Rule: use `dc.Soa` only on large homogeneous tables $N \ge 10^3$ with wide schemas
    scanning few columns**).
16. **Widening frameless cap to 128 KB unconditionally (docs/102).** Helped `richards` (-26%) but regressed
    multi-function apps (`sqlalchemy_declarative`, `2to3`) from double-compiling 55–128 KB bodies. **Rule: keep default
    cap at 48 KB / 128 blocks / 48 locals unless gated by runtime hotness.**
17. **Extra inline QSBR lock-free branches in `dict_lookup_tuple2_inline` & `lru_cache_hit_inline` (docs/105).** Added
    I-cache pressure and slowed `jq` and `minitui` (+3.5%); reverted immediately. **Rule: keep hot inline callsites
    compact and call shared `@mir_fn` stubs on cold paths.**
18. **Raising `_COLD_BRANCH_MIN_INLINE` to 64 (docs/112).** Broke Tier-1 callees that promote at 16 entries before
    reaching 64 branch samples; reverted to 16.
19. **`_Py_NewRefWithLock` & lock-free-only `_Py_TryIncrefCompare` in concurrent GC marking (docs/121).**
    `_Py_TryIncrefCompare` fails on the 49–99.4% of objects sitting at `ob_ref_shared == 0` (halting at 1/600k nodes),
    while `_Py_NewRefWithLock` permanently sets `_Py_REF_MAYBE_WEAKREF`, breaking `_PyObject_IsUniquelyReferenced` and
    slowing owner-thread bulk dealloc by **+20.4%**. **Rule: hold a strong pin on `parent` (immutable lock-free or
    critical-section locked) and use plain `Py_INCREF`/`Py_DECREF`, which restores exact `ob_ref_shared == 0`.**
20. **`PyRefTracer_SetTracer` for generational candidate-set GC (docs/121).** Imposes a 5–15% mutator allocation tax
    and collides with user profilers; rejected in favor of zero-mutator-overhead parallel STW #2 mimalloc page scanning.
21. **Keeping `astvm` in default `bench_real` sweeps (docs/112).** Spent ~19 min compiling giant ~13 KB AST dispatchers
    (82% linear QBE `assemble`); excluded by default via `DEFAULT_EXCLUDED_REAL_WORKLOADS` while remaining runnable
    directly.
22. **Heap types in `llpy` `emit_inline(..., exact=...)` (docs/104).** Refused on the owner's ruling: heap types allow
    `__class__` mutation and can die; `exact` accepts only static `Py_TPFLAGS_IMMUTABLETYPE` types (excluding
    `ModuleType`).
23. **Boxed Python `int` bitmasks & `set[int]` in QBE `spill`/`stack`/`rega` (docs/134, 137).** Sped up `base_parse`
    `2.8x` under ceval, **but regressed Tier-2 self-accel by `+48%`** (`968.9 -> 1,430.5 ms`; `stack` `4.77x` slower,
    `rega` `1.81x`). **Rule: keep hot compiler passes on unboxed `array.array` / `SparseBitIntSet` loops and always
    benchmark both plain and self-accel.**
24. **Degrading despecialized `LOAD_GLOBAL` to `ReadGlobal` (docs/134).** Regressed `go` `1.26x`, `chameleon` `1.20x`,
    and `deltablue` `1.17x` from mutation deopt storms. **Rule: use live-updated mutable-global cells (`wn.live_refs` /
    `GlobalCell::ref`), not invalidating `ReadGlobal`.**
25. **Raising `_nl_scan_list` cap `32 -> 256` in `ll_close_unique_if_nofin` & lock-free QSBR `ll_dict_iter_step`
    (docs/134).** The `256` cap regressed `genshi_xml` `1.39x` from $O(n)$ pre-scan overhead; lock-free QSBR dict
    iteration segfaulted on multithreaded `dask` under concurrent resize. **Rule: cap `list` scans at `32` (raise only
    `set`/`frozenset`) and keep `mutex_trylock` on shared dicts.**
26. **Single-threaded `ST_HEAD_ADDR` fast paths & `paal/_rt/arena.{cc,hh}` (docs/127, `fd1b7aba`).** TSan caught live
    `ST_HEAD_ADDR` races against `add_threadstate`; deleting it completely made `hirbench real` slightly *faster*
    (`0.496x` direct, `0.537x` hookless). `arena.{cc,hh}` was moved to `x/` in favor of `PaalStructMeta` / `dc.Packed`.
    **Rule: never reintroduce single-threaded global switches.**
27. **`CHECK_BREAKER_DIRECT_LEAVE`, `ISINSTANCE_COMPACT_GATE`, & `super()` splice bonus in `richards_super`
    (docs/123, 131).** `CHECK_BREAKER_DIRECT_LEAVE` regressed `goyaml` `+20.7%` (5 ms switch ticks caused storms);
    `super()` splice bonus pushed `Task.runTask` past `max_blocks=128`, stripping `[FL]` and regressing `richards_super`
    `1.55x`.
28. **Predecessor worklist in QBE `live.py` & cross-STW `Py_INCREF` in `gc.cc:abandoned_sweep_visit_cb` (docs/123, 124,
    137).** The liveness worklist lost `3.73 vs 3.49 s` on `arm64`; `abandoned_sweep_visit_cb` broke CPython's
    `ensure_shared_on_resize` assertion on live C-local lists and was replaced with single-STW `abandoned_os_list`
    walking + `AbandonedPolicy`.
29. **Eager live self-compilation (`self_threshold=1000`) after `preload_self=True` (docs/135, 136).** Turned `hirbench`
    cold-to-settled from `93.4 s` (`bundled_only`) into `172.1 s` (`bundled_sa`) and added `195` late compiles on CBOR.
    **Rule: disable ordinary self-enqueue once compiler artifacts preload (`adaptive_self=False` default).**
30. **Blanket dominator-only GVN in `paal/qbe` (docs/146).** Switching GVN globally to dominator-only to stop `switch`
    arm hoisting broke JIT 2-way `J.jnz` diamond CSE (`+599` insns / `+324` spills on `opt_HttpHeaders_unpack`).
    **Rule: scope non-dominating GVN checks strictly to `J.jmptab` switch arms (`0` JIT/golden diffs).**
31. **Uncapped multi-block inlining in `_PyEval_EvalFrameDefault` & loop-containing single-site inlining (docs/146).**
    Uncapped bottom-up inlining inflated FT `_PyEval_EvalFrameDefault` from `3,409 -> 8,623` blocks (`fib(28)`
    `5.33x -> 6.26x`), and single-site inlining of loop helpers bloated `list_sort_impl` `631 -> 1,300` insns. **Rule:
    cap multi-block caller growth (`max_caller_blocks = 1536`) and block single-site loop merging into large looped
    callers (`>= 32` blocks).**
32. **Naive 3-arg `getattr` fallback without lazy-dict probing (docs/141).** Falling back to cold
    `PyObject_GetOptionalAttr` on materialized `PyFunction_Type.__dict__` regressed `django:template`
    `25.60 -> 27.71 ms` until lock-free `ll_load_dict_at_offset` was added (`24.79 ms`, `1.482x`).
33. **Pure C-callback wall-clock expectations for hookless `vectorcall_entry` frameless dispatch (docs/142).** Achieved
    `0/1000` framed pushes cleanly, while pure C-callback wall time stayed parity (`0.98–1.05x`) because CPython's
    L1-hot datastack push costs only a few nanoseconds compared to `hot_code_state` + `FramelessGuard` + C loop
    overhead.

### 7.2 Measuring

1. **Always use a PGO+LTO reference interpreter (docs/68).** Plain `-O3` is 1.55x slower; every pre-docs/68 ratio is up
   to 1.55x too kind.
2. **Only quote in-repo reproducible commands (docs/59).** If a tool disagrees with a scratch script, fix the tool.
3. **Instruction counts are honest and incomplete (docs/70, 80–82).** On Zen 2, executed 64B cache lines (~50 cycles
   each) and taken branches matter far more than raw instructions; always check `x/hirvary.py --foot --jobs 6 --repeat
   6` (with `cwd=tree` isolation, docs/85) on all four `real` programs, plus `x/pyperfbench.py`.
4. **Every timing variant runs from a detached snapshot (`@TREE`), never a tree you are editing** (`DEVELOPING.md`).
5. **Process variance is 2.7–4.5% on small/flat workloads** (docs/81); use >=6 processes per variant for small diffs.
6. **Watch GC-heap distortion (docs/94, 99):** compiler-thread Python objects and `paal/llpy` AST caches inflate cyclic
   GC scans on `gc_traversal` / `create_gc_cycles` / `btree_gc_only`; report `pyperformance` both with and without them.
7. **Always check who compiled what and deopt counts** (`x/hirweights.py`, `x/hirstorms.py`, `x/hirrefused.py`,
   `x/hirforms.py`) before trusting a number.
8. **CPU frequency scaling (`schedutil`) & single code-layout bias (docs/104).** Idle cores running at 2.2 vs 3.8 GHz
   and one accidental code alignment flipped micro-benchmark ratios by 5–8%. Pin to one CPU, warm >=0.3 s, and average
   across multiple padded layouts (`--pads 8`).
9. **`shutdown_runtime()` clears `paal_st_head` in 5 footprint tools (docs/104).** `hirvary --foot`, `hirdiff`,
   `hirlines`, `hirowners`, and `hirperf` shut down compile threads before measuring, which clears `paal_st_head` and
   forces multithreaded slow paths (+5–7% total insns on `http_ping`/`marshal`).
10. **Detached-worktree `.pth` shadowing (docs/113, 116, 120).** `.venv`'s editable `.pth` puts `/work/git` ahead of
    `PYTHONPATH`; for A/B worktree benchmarks, strip `/work/git` from `sys.path` and assert
    `os.path.realpath(paal.__file__).startswith(worktree_root)`.
11. **Check `.venv` vs `.venv-pgo` (`CONFIG_ARGS`) before quoting ratios.** This host keeps both plain `3.15.3t`
    (`.venv`) and PGO+LTO `3.15.3t-pgo-lto` (`.venv-pgo`); always verify `CONFIG_ARGS` and state the exact build.
12. **Big-app settle caps vs steady-state throughput (docs/123, 127, 134).** Default 60 s `bench_pyperf` settle caps
    under `-j 6/-j 8` leave large apps (`regex_compile`, `docutils`, `sphinx`, `sqlglot_v2`, `sympy`, `dask`) in
    `still_compiling`; verify big apps with `--settle-timeout 180` or `-j 1`, and use `x/pyperfprof.py` (`x/ipsampler.c`)
    for real 2000 Hz SIGPROF attribution.
13. **Separate user-idle vs full-idle, and prepack selection vs runtime installs (docs/136, 137).** A user-only queue
    barrier hides queued self-compiles; track `captured_share`, `bundled_share`, `last_preload`, and `deopt_sites`
    separately, and use paired/same-process controls on noisy VMs.
14. **Decouple `Builder` record reading from MIR->QBE pass timing & never execute saved IL fixtures (docs/136, 137).**
    `bench_qbe` times IL record construction (`11.5%` preloaded CPU on the 5 cases) whereas production compiles call
    `build_qbe_fn` directly, and the 5 legacy `jitcases` have zero `ColdMap` sites. Saved IL embeds process-local call
    addresses and must only be compiled, never executed.
15. **App-benchmark pairing, 1-vCPU oversubscription, & GC-pause attribution (docs/138, 139, 141).** Realistic
    frameworks (`x.bench.apps`) expose warm-up/settling cliffs (1-vCPU thread ping-pong) and cyclic-GC pause bloat
    (`gc.collect()` `9.6 -> 47.3 ms` from abandoned preload segments and imported compiler modules) that steady-state
    microbenchmarks miss; always measure paired steady-state, cold/restart 30s work, live GC objects, and
    `gc.collect()` median pause together.

### 7.3 Soundness: bug classes that recur

1. **Replacing the evaluator means doing all of its job:** frame teardown, frame chain, `instr_ptr`, recursion depth,
   eval-breaker / signals, `last_profiled_frame` (3.15), `generator_return_kind` (3.15).
2. **"Correct under interpreted callers, fatal under jitted ones" (docs/32, 34):** always test compiled callers of
   compiled callees and deopts under them.
3. **Every exit from off-frame state must put the frame right:** `Leave`, `Raise`, `break`, back-edge check, call-out,
   generator suspend, frameless resume (`paal_hir_own_pushed` MUST run *before* closing `state.drops` so `__del__` sees
   exact refcounts, docs/88).
4. **Call-target validity:** function identity != code identity (`f.__code__ = ...`); `PyFunction_SetVectorcall` does
   NOT fire `PyFunction_AddWatcher` (docs/93), so watched `GuardFunction` must still check `vectorcall` + monitoring.
5. **Free-threaded 3.15t container internals:**
   - `NULL` stackref is not zero bits; read from shared object -> own before use; overwrite visible slot before closing
     old value.
   - `list_iterator` marks exhaustion via `it_index = -1` *without* clearing `it_seq` -> use unsigned `u64(idx) <
     u64(ob_size)` (docs/98).
   - `_PyListArray` puts `ob_item` at `+8` inside a QSBR-freed header -> never `PyMem_Free(ob_item)`; use `PyList_Clear`
     (docs/98).
   - `array.array` supports weakrefs -> never put it in `NO_FINALIZER` (docs/94).
6. **Watch subtle guard & descriptor semantics:**
   - `paal_issubclass_remembered` must NOT short-circuit `derived == item` for `ABCMeta` (`__subclasshook__` runs first,
     docs/90).
   - `DictItem` on top-level `try: d[k] except KeyError:` must check `instr.handler is None` or use `Landing` (docs/89,
     90).
   - `entries.stubs()` before `paal.install()` saw `code_extra_index == -1`: use unsigned `cugtl` and refuse caching
     uninitialized index (docs/98).
7. **QBE / SSA / CFG pitfalls:**
   - Bare `jnz` tests 32 bits — test bitmasks and pointers at 31/32 and 63/64 (docs/58, 80).
   - Split critical `Branch`/`ForIter`/`Send` edges before inserting loop or genexpr phis (docs/99).
   - Zero-initialize `_resumed_home` when all body stores become non-leaving (docs/90).
   - Don't skip `stack.reuse_slots` under `fast=True` when spill frame > 128 B (deep generator stack overflow, docs/98).
   - `Callees.record` must not re-dereference a previously recorded `PyFunctionObject*` when promoting to poly table
     (`note=False` for `prev_fn`, docs/99), and must filter lexically nested closures (`func_code in co_consts`, docs/90).
8. **Other people's tests find what yours cannot:** run `paal.tools.soak`, `--hir-refs 8`, and `--hookless`. For rare
   crashes, diff `PAAL_DIAG=dump=il` between crashing and clean children (docs/75). Give tests fresh code objects so
   profiles and storm counts don't leak across tests.
9. **CPython 3.15t ABI traps (docs/100, 108, 115):**
   - `PyStackRef_NULL_BITS == 1` (never 0; distinct from `SPEC_NULL = 0` in `deopt_vm`).
   - `frozendict` **can** have split tables (`ma_values != NULL`) via `frozendict(obj.__dict__)`; `sentinel` has
     writable `__module__` — put neither in `_NO_FINALIZER_TYPES`.
   - `IntToFloat` must guard `|x| <= 2**53` (59-bit `Rep.INT` exceeds 53-bit `f64` precision).
   - Skip `_Py_HandlePending` when `ip[-1] == LOAD_SPECIAL`; reject `_Py_AFTER_ITEMS` in `PyMemberDef` plans; wipe
     `build/` on same-ABI patch bumps.
   - Raw `CodeType` containing opcodes `>= MIN_INSTRUMENTED_OPCODE` (236) with `_co_monitoring == NULL` segfaults
     CPython itself in `_Py_GetBaseCodeUnit`.
10. **Free-threaded concurrency, TSan, & ASan traps (docs/100, 107, 109–110):**
    - `is_unique_unlocked` requires `ob_mutex == 0 && ob_ref_local == 1 && ob_tid == tid && ob_ref_shared == 0`
      (`ob_tid == tid && !GC_BITS_SHARED` alone races with cross-thread weakref callbacks).
    - Never pass `obj + OB_MUTEX_OFF` to `mutex_trylock`/`mutex_unlock` (they add the offset internally — enforced at
      compile time in `llpy/compiler.py`).
    - `PyFunction_AddWatcher`/`PyType_AddWatcher` from compile threads must run inside `_PyEval_StopTheWorld`.
    - Short-circuit `ldarl(st_head_addr) != 0` *before* loading `interp->threads.head` (TSan race with
      `add_threadstate`).
    - `paal_hir_finish_pushed` must call `paal_rt_frame_ensure_thread_bytecode` so mid-function resumes never execute on
      shared `tlbc_index == 0` bytecode.
    - ARM64 requires `ldarl`/`stlrb` on lock-free container/entry/generator-state ops and must not delete dead-result
      `O.casb`/`O.xcasb`/`O.ldarl` instructions in `rega.py`.
    - Under ASan, always use `__asan_{load,store}N_noabort(addr, size)` (fixed-size helpers miss unaligned
      granule-straddling overflows) and runtime-align packed `O.alloc8` slots (`(raw + 7) & -8`) because odd 4B spill
      slots leave `e.fn.slot` 4-byte aligned.
11. **PEA, SSA, & Deopt Mini-VM traps (docs/105, 110, 112–114):**
    - Track exact `ObjState.live_refs` before materializing a virtual container (multiple live owned aliases otherwise
      cause refcount=1 UAF); propagate `coupled_vids` bidirectionally and clear per-block couplings on loop re-analysis;
      carry loop-invariant `SyntheticPhi`s across all back-edges; guard conditional `live_flag` locals on merges.
    - Partition `state.drops` into `(callee_drops, caller_drops)` in `CalleeResumer._finish_pushed` using edge-accurate
      `Phi` liveness; clear `live_unboxes` barriers even when `FoldConstants` returns `MUTATED_OP`.
    - Keep `LoadField(cold_attr=...)`, `IsSubclass`, and `abc_cached` `IsInstance` disallowed in `frameless.py`.
    - Preload read-only `alloc8` virtual-iter/frameless slots via `b.load` before `ColdExit`/`ColdCall` so QBE
      `promote()` keeps hot loop counters in SSA registers; keep `rbp`/`x29` whenever `fn.cold_sites` is non-empty.
12. **Vault & AOT codegen traps (docs/101, 113–115):**
    - Symbolize canonical primitives (small ints, immortal interned strings) *before* mutable-dict provenance hints so
      `GlobalValueCheck` never validates `mod[k] is mod[k]` tautologically; validate dynamic globals via
      side-effect-free `ValueEqualCheck` / `ObjTypeRef`.
    - Never bake `PYTHONHASHSEED`-dependent hashes when `Emitter.relocating` is true; keep every `DeoptTable` pointer
      exclusively in `consts[]`.
    - Always clone `PyCodeObject`s (`clone_attr_code`) in shared AOT dataclass installers so each class gets its own
      `co_extra` slots; never `exec` hot generated code into a plain `dict` (HIR requires a `sys.modules` `ModuleType`).
13. **Scratch-heap & concurrent GC traps (docs/105, 111, 121):**
    - Always read code attributes via `paal/bytecode/codeattrs.py` on `paal-scratch` (reading `code.co_varnames` lazily
      pins untracked tuples into `_co_cached` on scratch GC pages); never allocate `PyWeakref_NewRef` on scratch when
      `paal_rt_tls_self` is set.
    - Never write `ob_gc_bits` concurrently (`_PyObject_SET_GC_BITS` is non-atomic RMW); keep concurrent mark bits in
      out-of-line `MarkBitmap`.
    - Call `_Py_qsbr_quiescent_state` every `<= 64` nodes (`+231.6 MB` RSS cliff at 200 ms hold) and detach
      (`QSBR_OFFLINE`) whenever idle.
    - Apply the heap-edge rule for `list`/`set` (`LIST_APPEND`/`SET_ADD` mutate unlocked while stack-only); disable
      per-thread `unique_id` on reclaimed heap types, code objects, and dicts inside STW before `tp_clear`/`Py_DECREF`.
14. **Free-threaded locking, monitoring, & PEP 649 traps (docs/127, 130, 132, 134):**
    - `rt_lock` must be a detaching `PyMutex` (holding non-detaching `PyThread_type_lock` across
      `PyUnstable_Code_SetExtra` / `Py_CLEAR` deadlocks with `_PyEval_StopTheWorld`).
    - CPython 3.15t PEP 649 publishes `__conditional_annotations__` as a module exact `PySet_Type` mutated by unlocked
      `SET_ADD` (`set_table_resize` frees `oldtable` via `PyMem_Free` without QSBR) -> defer exact `PySet_Type` to STW
      #2 in `paal/gc`.
    - Mid-function deopt into `_PyEval_EvalFrameDefault(..., throwflag=0)` bypasses `RESUME`'s `_MAYBE_INSTRUMENT` ->
      check `_co_instrumentation_version` and call `_Py_Instrument` in `frame_ensure_thread_bytecode` and `yield from`
      parent resumes.
    - `py_get_bytecode_copies` must hold `Py_BEGIN_CRITICAL_SECTION(co)` (`create_tlbc_lock_held` publishes
      `tlbc->entries[idx]` non-atomically); `ll_set_and_len` mutex check must parenthesize `(sa_tp == SET_TYPE_ADDR and
      not ...)`; `_sre` (`re.Pattern.{match,search,fullmatch}`) polls `PyErr_CheckSignals()` every 4096 steps so it
      must never be in `PURE_C_SPECS`.
15. **HIR pass, PEA, & lowering soundness traps (docs/123, 127, 130–132, 134):**
    - `AnalyzeIntRanges` (and `FoldConstants`) must exempt active `CalleeFrame.resumed` blocks (`callee.chain()`) from
      `dead_edges`, or spliced deopt returns get folded away.
    - PEA: isolate critical-edge materializations (`edge_out_state`), escape surviving operands of folded
      `DictLookupTuple2`/`Tuple2Eq`, cascade non-dominating `MatRequest`s on aborted `ResumedCut`, abort virtual args
      exposed across non-cut `Resumed`, include `vid` in `_dom_vr_cache`'s `dom_sig`, couple nested `slot.vid` on
      un-duped captures, track `pre_init_vids` for `init_rewind_clean`, enforce `rel_blks`/`vid_mats` mutual exclusion
      + `has_irred_back` pruning, and keep exact-frame `Box*` alive in `commitliveness.py`.
    - `BackEdge(observed=True)` must call `ctx.forget(keep_stack=True)`; `PopExcept.next_offset` must use
      `then.resume_offset` (not skipping `EXTENDED_ARG`); `VirtualBoundMethod` cleanup must exclude `state.drops`
      (`drop_ids`); `LoadStack` is not unconditionally non-null; `HoistInvariants` `entry_facts` must verify
      `_paths_clobber_free` across side arms; `OptimizeRefcounts` must never treat `borrowed` srcs as owned kills;
      `ll_getattr_site_frameless` must separate transient (`ptr(1)`) soft deopts from hard (`NULL`) misses.
16. **Vault & free-threaded relocation traps (docs/123, 127, 135, 136):**
    - Record and validate all class-level MRO assumptions (`ClassAttrCheck`) across processes; preserve `ScalarConst`
      provenance before matching mapped addresses; exclude `>= 64 GiB` anonymous ASan/TSan shadow mappings in
      `/proc/self/maps`; use raw `os.open`/`os.read`/`os.write` (never `builtins.open`) on background Vault paths;
      snapshot live dicts/mappingproxies (`dict.copy()`) and use atomic `.get(..., _MISSING)`; route `warm_vault`/
      `store_for_code`/`ensure_cached_entry_stubs` through `run_clean`; and despecialized root `CallKnown` must disallow
      frameless callers so unloaded optional entries don't storm.
17. **QBE / `asm`, malformed bytecode, & UBSan traps (docs/123, 124, 127, 128):**
    - Keep QBE CFG/GCM/copy/load traversals iterative under `recursionlimit=1000`; compute alias offsets modulo
      $2^{64}$; normalize reassociated 32-bit immediates; respect 32-bit `jnz` width in GVN; handle memory cycles in
      parallel moves & `x30` in ARM64 leaf frames; emit in-bounds narrow `load_aggregate()` loads (no guard-page
      over-reads); reject negative `StackSlot` opargs (`SWAP 0/1`, `COPY 0`) and guard `safe_base_code_unit()` on raw
      instrumented/executor opcodes; annotate C++->JIT & type-erased calls with `_Py_NO_SANITIZE_FUNCTION` for Clang
      UBSan; never pass `nullptr` to `memcpy`/`memcmp` even for `len == 0`; and note `UBSAN_OPTIONS` shares
      `sanitizer_common`'s `log_path` with `ASAN_OPTIONS`.
18. **C11 `_rt` conversion & concurrency traps (docs/143, 144, 145):**
    - Always zero-initialize C11 stack structs (`RetiredCompile retired = {0};` — lost C++ member zero-init caused a
      live `SIGSEGV` in `py_set_unboxed_entry`).
    - Never call `Py_DECREF` while holding a non-detaching mutex (`sweep_code_cache_impl` deadlocked under
      `g_live_list_mutex` on OOM); stash `oom_drop` and decref after unlock; pre-reserve `b->dict_keys`/`types`/`funcs`
      and roll back `globals` watch if `builtins` watch registration fails (`deps_watch_global` UAF).
    - CPython 3.15.3t invokes `func_watcher` (`handle_func_event`) *before* `_PyEval_StopTheWorld()` writes `__code__`/
      `__defaults__`/`__kwdefaults__` -> reject concurrent `deps_watch_func` via `FuncInflightMod` ring; always check
      `requested_size > PY_SSIZE_T_MAX - page_size` in `code_memory_new` and `Py_DECREF(tp)` in `code_memory_dealloc`.
    - Never expose uninitialized `NULL` slots in a GC-tracked container or call unlocked `_PyList_AppendTakeRef` while
      calling Python callbacks (`call_map_ctor` crashed against `gc.get_objects()`); buffer values off-container and
      populate the final list/tuple atomically after callbacks finish.
19. **Worker OOM, subprocess FD, & Linux `os.fork()` reap traps (docs/143, 145):**
    - Never poll `threading.Event.wait()` on background compile threads under OOM (`Condition.__exit__(*args)` leaks
      `_cond._lock` on `MemoryError`, deadlocking `paal.shutdown()`); use allocation-free `_StopSignal`.
    - Defer closing subprocess stdin/stdout FDs to `call()`'s `finally` whenever `in_flight` is True
      (`SubprocWorkerClient.close()`).
    - On Linux, `pthread_join()` can return slightly before `release_task()` decrements `/proc/self/stat` `nr_threads`
      -> poll `/proc/self/task/<tid>` disappearance (`wait_os_thread_reaped`) before `os.fork()`.
20. **Protocol dispatch, PEA spliced-callee, & Vault reprofile traps (docs/141, 142, 143, 145):**
    - Frameless `CallGetter` custom-Python post-processing (`__bool__`/`__index__`/`__del__`) must sync/materialize
      caller frames via `HIR_FINISH_POST_LEAF` (keeping temporary receivers alive across user callbacks).
    - Deferred PEA materializations (`commitsnap.py`) must take `mat_instr` from `mat_state` (not the spliced callee's
      original `alloc_op.instr`), or exception landing pads jump to callee bytecode offsets in the caller.
    - `Receivers`-only Vault reprofiling yields a 1-tuple from `Profile.operand_types(offset)` -> normalize operand slot
      positions in multi-operand lifters (`contains`, `subscript`, `load_super`); keep `LoadField.landing = None` on
      `slot_tp_getattr_hook` types and validate `FieldPlanCheck.require_generic_getattr` +
      `ClassAttrCheck('plain_dict'|'dunder')` in Vault.
    - Always isolate parallel `preload_modules` threads as scratch threads (`enter_scratch_thread()`/
      `exit_scratch_thread()`) and use atomic stores on seqlock writers (`_resolve_method_impl`).
21. **QBE & AOT C compiler soundness traps (docs/146):**
    - Never delete dead-result `ldar*`/volatile loads in `rega.py`; never emit ARM64 LSE acquire RMWs
      (`ldaddal`/`swpal`) targeting `wzr`/`xzr` (hardware silently drops acquire semantics); check load result class
      (`KL`) when `mem.promote` forwards to `loadsw`/`loaduw`; add `sl.off` when `load.py:_load` rebuilds hoisted
      addresses; keep volatility orthogonal to `MemoryOrder.RELAXED`; emit per-SP-change ARM64 CFA rows; use
      integer-only truncating 64-bit `/` & `%` (never Python `int(a / b)` float division); mask before shifting in
      `__builtin_bswap16`; and fail closed on unsupported `__int128` / Linux `long double` runtime lowering.

### 7.4 Working

1. **Decisions are the owner's; discuss before cooking** when the owner is at the keyboard with results or questions.
2. **Stay on the brief's priority** (section 2.8); price side quests and prefer the cheap exit.
3. **Validation must not eat the day:** in the small first (`check`), quick soak per change, long suites/soaks from
   detached snapshots in the background, full soak + `qemu-aarch64` at milestones (`DEVELOPING.md`).
4. **Report what was not done and what was not measured**, and call a projection a projection. Every work block ends
   with a numbered dev-log doc stating commands, commit, and verification.
5. **Say "I was wrong" in the log** when a number or conclusion is withdrawn, at the place it was made.


## 8. Looking things up

### 8.1 Words

| word | meaning |
| --- | --- |
| `hir` | the default typed-SSA JIT engine (`paal/hir`, `direct_entries=True` by default) |
| `rote` | independent unrolled specializing-interpreter engine (`paal/rote`; 0 imports of `hir`) |
| `baseline`, `opto` | historical built-in engine (`paal/baseline`); **deleted in docs/91** |
| `llpy` (was `ll`) | pure-Python AST->MIR intrinsic compiler & 269 immortal stubs + inline MIR templates (`paal/llpy`) |
| `vault` | opt-in persistent disk code cache for relocatable native artifacts & `llpy` stubs (`paal/hir/vault`) |
| `viz` | opt-in `JitTrace` black-box recorder & static HTML compiler inspector (`paal/viz`) |
| leave, deopt | compiled code handing execution back to the interpreter mid-function (sentinel return) |
| storm | repeated leaves at one site; triggers instant `miss_store` PIC expansion or per-site despecialization |
| `miss_store` | per-compile cold-path recording buffer populated on guard misses (zero hot-path cost) |
| splice, spliced body | a callee inlined into its caller as CFG/loop SSA (no purity wall) |
| lazy callee frame | `_PyInterpreterFrame` pushed with borrowed stackrefs around un-inlined call-outs inside spliced bodies |
| frameless entry | `fast_frameless_entry`: register-passing compiled entry with zero `_PyInterpreterFrame` on hot path |
| `DepSet` / `PaalDepBlock` | watcher-driven compile assumptions checked via one validity word + `CheckDeps` barriers |
| `VirtualRecord` / `Virtual*Iter` | escape-analyzed records, tuples, slices, and iterators kept in SSA registers, materialized only on cold exit |
| `PaalVirtPool` | per-thread TLS scratch pool recycling empty dicts & 1/2-tuples for spliced frames / varargs |
| PIC | polymorphic inline cache (2–6-way `Receivers` for attrs/methods/super; 2–4-way `Callees` for dynamic calls) |
| `Landing` | continuing past an `AttributeError`/`KeyError` handler without constructing the unseen exception |
| `Generic` / `Leaf` | bytecode instruction lowered generically / via a single `opinfo` recipe call |
| `observed` mode | frame kept current after calls because something materialized a frame object |
| watched global | dict-watcher-maintained word per global, read with one load (or folded via `DepSet`) |
| hookless | `install(hookless=True)`: no PEP 523 hook; entry via batched `vectorcall` swap + `sys.monitoring` |
| MIR / `cpy` / IL | machine-level IR / CPython protocol MIR macros / QBE intermediate language |
| the soak | CPython's stdlib test modules run plainly vs under `paal`, compared (`paal.tools.soak`) |
| `ceval` | CPython's interpreter eval loop |
| `[FL]` / `[UB]` | frameless register-passing direct entry / typed unboxed-int frameless ABI (14-bit `unboxed_sig`) |
| `Arena` / `PaalStructMeta` | 512 MiB 64 KiB-slab VA cage (`paal/_rt/arena.cc`) & `no_gc`/POD struct runtime (`structs.cc`) |
| `dc.Soa[T]` | pure-Python columnar Structure-of-Arrays dataclass storage (`__dataclass_soa_storage__`/`_view__`) |
| `PEA` / `ObjectDesc` | CFG-wide partial escape analysis (`paal/hir/passes/escape/pea/`) over `Alloc`/`Record`/`Tuple`/`List`/`Dict` |
| `OpTraits` / `OP_ID` | dense `0..195` op numbering and `IntFlag` / `frozenset` trait tables (`paal/hir/ir/optraits.py`) |
| `pygen` / AOT matcher | line-oriented codegen substrate (`paal/utils/pygen/`) generating `_dataclasses.py` & 26 `_matchers_*.py` |
| `O.coldmap` / `deopt_vm` | generic QBE stackmaps + compact `PDVM` v2 binary table interpreted by `paal/_rt/deopt_vm.cc` |
| `CodePool` / `ThreadCodeState` | lifetime-segregated code pools (`stubs`/`transient`/`optimized`) & Design A zero-STW reclamation (`reclaim.cc`) |
| `DebugConfig` / `CodeReclaimConfig` | localized `InstallConfig` dataclasses for sync single-thread debugging and opt-in code reclamation/eviction |
| `paal-scratch` / `paal-pool` | clean-heap isolation threads keeping compiler transient churn out of CPython's mimalloc GC segments |
| `MarkBitmap` / `paal/gc` | 2-level 32B-stride out-of-line mark table & walled-off concurrent cycle collector (`paal/_rt/gc.cc`) |
| the fuzzer | coverage-guided multi-engine differential JIT fuzzer (`paal/tests/fuzz/`) |
| `memory_model` | `'strict'` (default, cross-object linearizability via `HEAP_FREE`) vs `'relaxed'` opt-in (`docs/130`) |
| `ObjectLock` | non-blocking `ob_mutex` try-lock + `managed_dict == NULL` enabling `strict`-sound loop hoisting (`docs/134`) |
| `IntMask` | unboxed `Rep.INT` mask op breaking `big_ints` bitwise contagion (`ll_int_and_u59`, `docs/125`) |
| `dc.Packed` | pure-Python packed AoS dataclass storage (`paal/utils/dataclasses/packed/`, `docs/127`) |
| `.pvpack` / 3-layer Vault | v11 `zstd` LSM packfiles across Layer 1 bundled + Layer 2 `__pycache__/__paal__/11/` + Layer 3 opt-in shared (`docs/126`, `135`) |
| `cpu_caps` / LSE (`casalb`) | opaque 64-bit `Target` ISA capability bitmask (`CPU_CAP_ARM64_LSE`, ARMv8.1 `casalb`, `docs/134`, `135`) |
| `ScalarConst` / `ClassAttrCheck` | MIR integer provenance preventing address collisions & Vault cross-process MRO validation (`docs/127`, `136`) |
| `LowerHooks` / `LiftScopeStack` | composable Vault lowering hooks & scoped callee context manager from HIR capability DAG split (`docs/133`) |
| `UNBOXED_RET_FLOAT` / `MULTI` | `[UB]` ABI extensions for unboxed `f64` and `MULTI_TUPLE`/`MULTI_RECORD` out-buffer returns (`docs/134`) |
| `BundleConfig` / `adaptive_self` | programmatic hot-set wheel bundler + two-pass pre-settling & preloaded-compiler queue policy (`docs/135`, `136`) |
| `Analyses` (QBE) | per-`Fn` CFG/dom/use invalidation tracker replacing ad-hoc driver rebuilds (`paal/qbe/analyses.py`, `docs/137`) |
| `session fuzzing` / `oom` | long-lived stateful polluter fuzzing & isolated `_testcapi.set_nomemory` fault-injection harness (`docs/127`, `130`) |
| `UBSan` (`_Py_NO_SANITIZE_FUNCTION`) | Clang 18 UndefinedBehaviorSanitizer folded into ASan+UBSan+assertions build (`docs/128-ubsan`) |
| `try_clean_batch` | clean-heap Vault-hit batch drainer on `paal-clean` eliminating multi-worker 1-vCPU ping-pong (`docs/138`) |
| `lazy_compiler` / `qbe/lite` / `asm/lite` | thin Vault boot mode deferring heavy compiler module imports until first cold miss (`docs/141`) |
| `ObjectGetAttr` / `GetAttrDefault` | HIR ops for `super().__getattribute__`/`object.__getattribute__` and 3-arg `getattr` (`ATTR_ABSENT` + `ll_load_dict_at_offset`, `docs/141`) |
| `VirtualFunc` / `OP_MAT_FUNC` | non-escaping `MAKE_FUNCTION` + closure-tuple virtualization with cold `hir_deopt_vm` materialization (`docs/140`) |
| `CallGetter` / `HIR_FINISH_POST_LEAF` | unified direct/frameless protocol-entry dispatch (`__getattribute__`, `@property`, dunders) & frame-preserving custom post-processing (`docs/142`, `143`) |
| `_StopSignal` / `PaalForkHook` | allocation-free OOM-proof runtime stop lock & `os.register_at_fork` quiescing (`paal/workers/`, `docs/143`, `145`) |
| `RT_METHOD` / `_registry.c` | C11 `_Generic`/`_Static_assert` method/helper registry generated by `paal/tools/rt/gen.py` (`docs/144`) |
| `paal/tools/c` | pure-Python C11+GNU compiler, C-IR optimizer (+ IR LTO), and ELF64/Mach-O linker on `paal/qbe` & `paal/asm` (`docs/146`) |
| `readtp` / `.unlikely` / `plan_tail_duplication` | first-class QBE thread-pointer op, soft branch-layout hint, and emit-time `ret0`/`jmptab` tail duplication (`docs/146`) |

### 8.2 Which document for what

| if you need | read |
| --- | --- |
| **Anything newer than this summary (not compacted here)** | **147+ (read next, in order!)** |
| **QBE & AOT C (`paal/tools/c`) optimization rounds, two independent reviews, Slices 1–4A, `jmptab`-scoped GVN** | **146** |
| 9-hour stress session (C11 `_rt`, `paal/workers/`, live ASan+UBSan, `-UNDEBUG`, 5.88M malformed, 10 bugs fixed) | 145 |
| C++20 -> GNU C11 (`-std=gnu11`) conversion of `paal/_rt/` (`raii.h`, `vec.h`/`htab.h`, treap, `_registry.c`) | 144 |
| 6-hour stress session, cruel fuzzer expansion, live ASan+UBSan/OOM, 5 fixes (`watches`, `_StopSignal`, `CallGetter`) | 143 |
| protocol-entry `CallGetter` dispatch, plain `dict` subclasses (`GuardVersionSet`), frameless `vectorcall_entry` | 142 |
| `LOAD_SUPER_ATTR`/`ObjectGetAttr`, 3-arg `GetAttrDefault` (`ATTR_ABSENT` + lazy-dict), thin `lazy_compiler` Vault | 141 |
| `VirtualFunc`, generalized multi-stage `<genexpr>` fusion (`chain`/`next`/dicts), `**kw` `VirtualTuple`, tuple-ABC `issubclass` | 140 |
| app SIGPROF perf: quiet `OP_XCLOSE`, preload GC pinning, `CallBound` coroutines, `slot_tp_getattr_hook` specialization | 139 |
| 1-vCPU multi-worker settling cliff (`try_clean_batch`) & prepacked subprocess `--reloc-worker` | 138 |
| compiler CPU, post-deopt-VM cold code, QBE `Analyses`, lazy allocs & direct MIR `Phi`s | 137 |
| self-accel prepack settling, `ScalarConst`, Vault-loading-Vault, `adaptive_self`, QBE pass polish | 136 |
| portable wheel-bundled Vault v11, first-class `cpu_caps`, relocatable `bool_ref`, 3-layer storage, `bundle.py` | 135 |
| `pyperformance` SIGPROF (`x/pyperfprof.py`) & Waves 1–3 (`ObjectLock`, LSE `casalb`, `L1-Part B`, `M3`–`M6`, `L3`, `L4p1`) | 134 |
| HIR capability DAG decomposition (`lifting/capabilities/`, `LowerHooks`, `136` weakrefs) & Vault config records | 133 |
| roadmap S6 & M1–M6 (`_co_instrumentation_version`, QSBR `UnpackList`, hookless gens, M4 exceptions, M5 `arm64`, M6 GC/RC) | 132 |
| roadmap S1–S5 (`[FL]` widening, PEA inline-values `VirtualRecord` & `BuildTuple@Contains`, S4 close, S3 calls/attrs, S5 footprint) | 131 |
| audit fixes (`HIR-B1..B5`, `RT-B1..B9`), synth/OOM/pass-bisection fuzzer, & default `memory_model='strict'` | 130 |
| user-app SIGPROF profiling, `ll_close_unique_if_nofin`, split-table stores, hookless cache lines, & S1–S6/M1–M6 roadmap | 129 |
| folded Clang 18 UBSan support (`-fsanitize=undefined`, `_Py_NO_SANITIZE_FUNCTION`, `CodeMemory.write` UB fix) | 128-ubsan |
| external black-box fuzzing (`fusil`/`lafleur`), iterative QBE passes, Tier-1 Vault stubs, `StormReviewer` bounds | 128-external |
| 20-hour stress session, adaptive/session fuzzer, `ClassAttrCheck`, `gc.cc` PEP 649 set fix, `PyMutex rt_lock`, `ST_HEAD_ADDR` deletion | 127 |
| HIR Vault LSM `.pvpack` v10, `__pycache__/__paal__` routing, live `.py`/`.pyc` GC, `VaultConfig`, `vault` CLI | 126 |
| narrow `big_ints` (`IntMask`), `ClassMethodDescriptorType` (`int.from_bytes`), parallel loop tuple-unpack phis (`sha256` 6.32x) | 125 |
| QBE & `asm` correctness (aggregate ABI, parallel moves, linker), codegen (`-6.8%` bytes), & compile speed (`-22%`/`-26%`) | 124 |
| 10-hour stress session, `copy.py:_dwl`, hookless swaps, `sympy` 4A–4C, `gc.cc` `abandoned_os_list`, 23x faster lazy startup | 123 |
| compact $O(1)$ dataclass reprs (`repr_fn='or_none'|'short'`) across 61 IR/compiler/runtime modules | 122 |
| concurrent cycle collection (`paal/gc/`, `gc.cc`, Layers 0–2 done, Layers 3–4 design) | 121 |
| sync `DebugConfig`, acyclic collaborator DAGs, runtime global cleanup, 0 fns >= 8 KB | 120 |
| native Python 3.15t `paal/utils/{reflect,inject,marshal}/` modernization | 119 |
| `CodeMemory` lifetime pools, `MAP_JIT`, Design A zero-STW reclamation, opt-in eviction | 118 |
| HIR Tier 1–4 monolith decomposition, 26 AOT matchers, 0 fns >= 12 KB | 116, 117 |
| coverage-guided multi-engine differential JIT fuzzer (`paal/tests/fuzz/`) & Vault fixes | 115 |
| `paal/utils/pygen/`, two-stage AOT `dataclasses`, & sibling `_matchers_*.py` AOT | 114-pygen |
| cold-code reduction, QBE `O.coldmap` stackmaps, & C++ Deopt Mini-VM (`deopt_vm.cc`) | 114-cold-code |
| typed Maranget pattern matching (`paal/hir/matching/`), `OP_ID`, `OpTraits`, `fusions.py` | 113 |
| virtual `ListDesc`/`DictDesc`, PEA-aware inlining, `bench_dc_next`, `astvm` exclusion | 112 |
| opt-in live runtime self-acceleration (`self_accel=True`), user-first 4-queue scheduler | 111 |
| unified CFG-wide PEA (`passes/escape/pea/`), Optimization Garden, native `struct` ops | 110-pea |
| 4-layer AddressSanitizer support (`paal/mir/asan.py`, redzoned QSBR-safe `Arena`, Vault ASan) | 110-asan |
| pure-Python `dc.Soa[T]`, `ArrayCache`, QBE method decomposition, & QBE `Tmp`/`Ins` post-mortem | 109 |
| `Layers 1–6`, `PaalStructMeta`, 512 MiB `Arena`, `collections`, `[UB]` ABI, CPython 3.15.3t | 108-self-accel |
| `paal/asm` 2.3–22.5x performance optimization (encoding, decoding, text lexing, linking) | 108-paal-asm |
| 3-layer ThreadSanitizer support (`paal/mir/tsan.py`, `O.retaddr`) & 8 concurrency fixes | 107 |
| live self-acceleration readiness analysis & 5 blockers | 106 |
| 18-app `bench_real` profiling, 5 scratch GC leak fixes (`codeattrs.py`), `CallLruCache`/`DictLookupTuple2` | 105 |
| callsite `exact` static-type specialization in `llpy` `emit_inline` & measurement pitfalls | 104 |
| `bench_real` expansion from 4 to 18 real-world workloads | 103 |
| FT GC segment isolation (`paal-pool`), frameless cap (48 KB), lock-free containers, ASCII `frozenset` masks | 102 |
| PyPy-gap numeric/string/OOP optimizations (`ArrayBuf`, `Branches` probe, probe-0 dict, `FloatToInt`) | 101 |
| CPython 3.14.10t -> 3.15.2t upgrade (2-slot virtual iters, `StackRef`, lazy imports, `frozendict`, `sentinel`) | 100 |
| heap-neutral escape (B2/B3), zero-alloc coroutines, frameless PICs, `ll` strings, `VirtualDictIter` | 99 |
| `ll/builtins.py`, `miss_store` instant PICs, `paal/hir/vault/`, `paal/viz/` | 98 |
| hardware-sampled profiling (22 workloads), `fast_frameless_entry`, `VirtualRecord`, `_rt/helpers.cc` -> 29 `H()` | 97 |
| pure-Python `paal/ll` (`llpy`) AST->MIR compiler, inline MIR/QBE atomics, 59-bit `Rep.INT` | 96 |
| self-acceleration tuning, compile dedup state machine, virtual range/tuple iters, cold-call-diamond lesson | 95 |
| upstream `pyperformance` harness, compiler GC-cycle elimination, `int|float`, `array.array`, bitops | 94 |
| `DepSet` watchers, `OptimizeRefcounts`, `EscapeAnalysis`, `PaalVirtPool` | 93 |
| `ForwardLoads`, `SimplifyCfg`, `Inliner`/`CalleeResumer` split, string/call/landing wins | 92 |
| `paal/baseline` deletion, `rote` independence, `qbe`/`asm` rename & de-textification, `x/selfcompile.py` | 91 |
| lock-free probes, unprofiled-callee holdback, special/dunder splicing, fresh stores | 90 |
| polymorphic PICs, `direct_entries=True` default, `SEND` stub, constructor/wrapper/comprehension splicing | 89 |
| lazy callee frames (`paal_hir_push_callee`), RPO CFG/loop splicing, `FoldConstants`/`EliminateGuards` | 88 |
| measurement-driven parity (`x/hirforms.py`), 14 typed forms, `make check` gate, `test_queue` finalizer caveat | 86, 87 |
| `qbe`/`asm` amd64+arm64 code quality (literal pools, `stp`/`ldp`, `sink_cold_spills`, stack coloring) | 85 |
| HIR's own tiers, centralized `Probe` profiling, `InterpreterHints`, full decoupling from `baseline` | 82, 83, 84 |
| direct entries, Zen 2 64B cache-line cost model (~50 cycles/line), `Release` layout | 80, 81 |
| HIR's own calls, `Leaf`, non-pure spliced bodies (`CalleeFrame`/`Resumed`) | 79 |
| original `hir` architecture & design of record | 73-hir-assessment-and-design (and `-2`) |
| PGO+LTO correction, `rote`, no heap scans, CPython pin, charter | 68, 66, 63, 35–36, 00 |

### 8.3 Commands used every day (details: `DEVELOPING.md`)

```bash
make build                                                 # rebuild paal/_rt after C++ changes
make fix && make check                                     # ruff fix, then flake8 + ruff + mypy (commit gate)
./python -m pytest --skip-backends -n 32                   # main JIT suites (fast)
./python -m pytest --hir-refs 8 -n 32 paal/hir/tests paal/llpy/tests  # strict refcount check
./python -m pytest --hookless -n 16 paal/tests             # hookless vectorcall suite
./python -m paal.tools.soak [--hookless] [--full]          # differential soak vs CPython stdlib tests
./python x/hirbench.py real                                # real workloads (quiet machine)
./python x/hirvary.py http_ping --foot --jobs 6 --repeat 6 # LLC-pinned A/B timing + 64B lines
./python x/pyperfbench.py --columns "ceval,hir direct"     # upstream pyperformance suite
./python x/selfcompile.py --arch both --jobs 16            # offline self-compile census (amd64+arm64)
./python -m paal path/to/script.py                         # CLI launcher (--hookless, --rote, --self-accel, --reclaim-code, --max-code-bytes, -m, -c)
./python -m paal.viz --demo -o report.html                 # opt-in static HTML inspector
make fgc                                                   # fix + gen (dataclasses, 26 matchers, manifests, .gitattributes) + check
make clang-tidy                                            # C++20 static checks on paal/_rt/*.cc
./python -m paal.tests.fuzz run --jobs 4 --seconds 45      # coverage-guided differential JIT fuzzer (--modes, --threads, --vault)
./python -m paal.tests.fuzz session --jobs 4 --seconds 60  # long-lived stateful polluter session fuzzing
./python -m paal.tests.fuzz oom --jobs 8                   # isolated _testcapi.set_nomemory OOM fault-injection harness
./python -m paal.gc.bench --section collect                # concurrent cycle collector benchmarks (paal/gc/)
./python x/asmbench.py --repeat 3                          # paal/asm encode/decode/text benchmarks
./python x/pyperfprof.py profile ...                       # 2000 Hz SIGPROF + HIR structural pyperformance diagnostics
./python -m paal.hir.vault info --epoch-manifest           # inspect v11 Vault packs, cpu_caps, and portable epoch manifest
./python -m paal.hir.vault bundle --workers 6              # discover compiler hot set & build portable baseline .pvpack
make bundle-vault                                          # build local portable wheel bundle into paal/hir/vault/bundled/11/
make gen-rt-registry                                       # regenerate paal/_rt/_registry.c from RT_METHOD/RT_HELPER macros
PAAL_BUILD_DEBUG=1 make build                              # build C11 paal/_rt with -Og -g -UNDEBUG (enables C assert() checks)
./python -m x.bench.apps paired django:portal --workers 3 --reloc-worker  # paired Django/FastAPI app benchmarks
./python -m paal.tools.c probe -o host.json && ./python -m paal.tools.c build --bundle host.json -o app main.c  # pure-Python C11 compiler/linker
# Note: use .venv-pgo/bin/python (CPython 3.15.3t PGO+LTO) for benchmark ratios against ceval when .venv is plain -O3.
```

*Maintaining this document*: this is a compaction covering docs **00 through 146**.
Do not edit new history into it piecemeal; read any newer docs (**147+**) not yet summarized here in order after this,
and when those grow long enough, compact again and update the boundary here and in `README.md`.
