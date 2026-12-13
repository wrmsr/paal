# START HERE. READ THIS FIRST - INSTEAD OF THE 100 DOCS BELOW IT.

**If you are an agent beginning a session on paal: this is the document to read, whole, before anything else.**
It compacts docs **00 through 99** plus the pre-doc-100 structural cleanups (`paal/ll` -> `paal/llpy`, modular
`paal/_rt/`, `python -m paal` CLI, `paal/viz/` split) — seven months of dev log — into one place: what paal is for,
what it is compared with, how the code got to where it is, where it is going, and what was tried and dropped and why.
Updated on 2026-12-03 at commit `d3de639` (state just before implementing `docs/100-cpython-3.15.2-upgrade.md`).

**Do not read docs 00-99 through.** They are kept as the historical record; look one up when this document cites it and
you need the detail (the index is section 8). Three things are *not* replaced by this document and are worth their
context:

- **Any document numbered 100 and above.** They are newer than this. Read them after this, in order (starting with
  `paal/docs/100-cpython-3.15.2-upgrade.md`).
- **`docs/73-hir-assessment-and-design.md`**, sections 4 to 9: the design of record for `paal/hir`. Read it before
  making deep architectural changes to `hir`.
- **Repository root**: `DEVELOPING.md` (how work is done in the container: builds, checks, the soak, measuring, arm64 —
  read it before running anything long), `CODESTYLE.md` (how code is written), `CAVEATS.md` (where paal may be told
  apart from the interpreter, by agreement).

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
  `VirtualDictIter`, and `VirtualListSlice` (docs/93, 95, 97–99).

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

~~The immediate work starting after this compaction is **`paal/docs/100-cpython-3.15.2-upgrade.md`**: upgrading the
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

### 8.2 Which document for what

| if you need | read |
| --- | --- |
| **CPython 3.15.2t upgrade plan & mirrored-internals checklist** | **100** (read next!) |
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
./python -m paal path/to/script.py                         # CLI launcher (--hookless, --rote, -m, -c)
./python -m paal.viz --demo -o report.html                 # opt-in static HTML inspector
```

*Maintaining this document*: this is a compaction covering docs **00 through 99** (and pre-100 structural cleanups).
Do not edit new history into it piecemeal; read docs **100+** in order after this, and when those grow long enough,
compact again and update the boundary here and in `README.md`.
