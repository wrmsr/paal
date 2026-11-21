# START HERE. READ THIS FIRST - INSTEAD OF THE 80 DOCS BELOW IT.

**If you are an agent beginning a session on paal: this is the document to read, whole, before anything else.**
It is docs 00 through 78 - six months of dev log, 1.15 MB - compacted: what paal is for, what it is compared with,
how the code got to where it is, where it is going, and what was tried and dropped and why. It was written on
2026-11-18 at commit `93a1c7b`, from a full re-read of every document.

**Do not read docs 00-78 through.** They are kept as the record; look one up when this document cites it and you
need the detail (the index is section 8). Three things are *not* replaced by this document and are worth their
context:

- **Any document numbered above 78.** They are newer than this. Read them after this, in order.
- **`docs/73-hir-assessment-and-design.md`**, sections 4 to 9: the design of record for the engine all current work
  is on. Section 5 here summarises it; read the original before changing hir's architecture.
- **Repository root**: `DEVELOPING.md` (how work is done in the container: builds, checks, the soak, measuring,
  arm64 - read it before running anything long), `CODESTYLE.md` (how code is written), `CAVEATS.md` (where paal
  may be told apart from the interpreter, by agreement).

Throughout, "the owner" is the person whose project and whose programs this is. Their rulings are quoted where the
words matter, with the date. They read the dev log, they run things on their own machines, and they have corrected
the direction more than once - section 7 is mostly the price of each correction.

Contents: 1 what paal is, in a page; 2 the point of it; 3 the rules that follow; 4 other systems; 5 how the code
got here; 6 where it is going; 7 what was tried and dropped, and what it taught; 8 looking things up.


## 1. What paal is, in a page

paal is a JIT compiler for **unmodified CPython functions**, written in Python, for the **free-threaded** build of
exactly one CPython release (3.14.10t today). `paal.install()` and a program's ordinary functions are, once hot,
compiled on background threads of the same interpreter and run as native amd64 or arm64 code; anything compiled code
cannot continue with goes back to the interpreter in the middle of a function ("leaving", "deopt") with the frame
exactly as the interpreter would have had it.

It is meant to do for **ordinary, well-factored, object-oriented Python** - "glue" - what HotSpot does for ordinary
Java: accept a warm-up, profile, speculate on what the profile says, **inline deeply**, and then remove what
inlining exposes - the calls, the frames, the attribute lookups, the reference counting, the small objects. It is not
a numeric JIT and is not trying to be.

The compiler, both back ends (a port of QBE, and an assembler) and every tool are Python. One C++ extension,
`paal/_rt`, holds what Python cannot do: the entry points, executable memory, a handful of runtime helpers.

Where it stands, on the four "real" programs (the owner's own library code: an HTTP server's request, object
marshaling, a streaming JSON parser, a SQL renderer), against a PGO+LTO interpreter, on amd64, settled:

| | interpreter | built-in tiers | hir |
| --- | --- | --- | --- |
| http_ping | 9.33 ms | 0.80x | 0.77x |
| marshal | 4.84 ms | 0.69x | 0.67x |
| json_stream | 6.28 ms | 0.77x | 0.74x |
| sql_render | 5.16 ms | 0.81x | 0.79x |

(`./python x/hirbench.py real`, docs/78.) On an asyncio workload no engine beats the interpreter (docs/76). **The
far goal is, in the owner's words, "a mythical 5x-10x speedup of http_ping".** And, 2026-11-18: "we're still a long
way from seeing any kind of glimmer of performance that would justify using all this in the first place."
Everything in section 6 is about that gap; the working belief, argued in docs/73, is that the remaining factor is architectural - facts and values
that die at every block join, call and inlined-body boundary - and not a matter of more fast paths.

There are three engines in the tree, selected at `install(engine=...)`:

- **built-in** (`paal/baseline`, the default): a first tier that unrolls the interpreter and records types and
  targets ("baseline"), and an optimizing tier ("opto") that recompiles from those recordings. 11,000 lines, of
  which one single-pass lowering is 6,000. It works, it is the measured best on some programs, and it is **a dead
  end by decision**: it is kept running, unchanged, until the owner says to delete it.
- **rote** (`paal/rote`): CPython's specializing interpreter unrolled, reading the interpreter's own inline caches.
  A measuring instrument and a reference; not a speed tier (it loses to the interpreter on real code).
- **hir** (`paal/hir`): a typed SSA graph with frame states, optimization passes over it, then the shared back
  end. **All new work goes here.** It is meant to *replace* the built-in engine, not to stand on it.


## 2. The point of it

This is the section to have in mind when deciding what to work on. Most wasted weeks in the log (section 7) were
weeks spent on something this section rules out.

### 2.1 The code it is for

The owner's code, and code like it: large, long-lived, **multithreaded server processes** written in a
data-oriented, Java-like style. Their words (2026-11-12): "our eventual goal workloads are jvm-like large
multithreaded processes, so large heaps will be normal." Concretely, as the real programs show it:

- **Many small functions and methods that mostly call other small functions.** One request of the HTTP server is
  953 calls in 458 us (docs/53); it executes about 7,400 *distinct* bytecode instructions, most of them two or three
  times (docs/70). There is no hot loop. The profile is flat.
- **Tiny records**: frozen (and non-frozen) dataclasses, NamedTuples, enum members as class-level defaults
  (`_state: State = State.NEW`), made and dropped constantly.
- **Checks everywhere**: `check.not_none(x)`, `check.state(...)`, `check.isinstance(...)` - where `check` is an
  *instance* bound by an import, so each is an attribute read, a bound method and a call of a two-line body.
- **Properties, `super()`, classmethods, abstract base classes** (`isinstance(x, SomeABC)`), weak references
  (`self.__ref()`), lazily computed attributes (`try: return self._lower` / `except AttributeError: ...`),
  exceptions used as control flow (25 raise-and-catches a request).
- **Call sites that settle**: after warm-up nearly every site sees one receiver type or callee, a few see two, a few
  (dispatch tables, visitors, handlers) see many. Mono-, bi-, megamorphic - the JVM's taxonomy.
- **asyncio.** By the owner's account most of their real work runs under it. Coroutines awaiting coroutines,
  `async with`, async generators, queues. Sync code came first "without closing the door on async"; the door is
  not closed, and the asyncio numbers (no gain at all) are a standing finding, not a solved problem.

What makes such code slow in CPython is not arithmetic. It is the *abstraction*: every call makes and tears down a
frame (about 130 instructions in the interpreter), every attribute read is a guarded lookup, every value is a boxed
object with a reference count that is written on each use, every small record is a heap allocation. None of it is
essential once you know - as a profile tells you - which function a call reaches and which class an object is.

### 2.2 HotSpot's shape

The model is the JVM's, stated by the owner again in the brief for this document: "hotspot-style big glue code
optimizer, numeric performance nice to have but absolutely not the point, heavy inlining, freethreaded only,
aggressively pure python / minimal c++ rt".

- **Warm-up is accepted.** The compiler is Python and takes 50-500 ms a function; it runs on background threads.
  What is judged is the code after specialization settles. (Warm-up is still *reported* with every steady-state
  number - docs/61 measured the curve after a "1.6x until optimized" guess of mine turned out wrong - and compile
  throughput has, at times, been the binding constraint on real programs. But it is not what the design optimises.)
- **The interpreter profiles; the compiler speculates; a failed speculation leaves.** Every optimization is a bet on
  what was seen, guarded, with the interpreter as the fallback at that exact instruction. Each kind of bet has a
  runtime check on the bet itself: code that keeps leaving at one instruction ("a storm", 64 leaves) is recompiled
  with that instruction taken as it is written.
- **Inlining is the optimization the others stand on.** HotSpot's lesson as docs/54 put it: guards are not the
  cost; remove *the call, the frame, the allocation, the memory traffic*, in that order. A spliced call saves about
  340 instructions; nothing else done to a call saves much (docs/71). And everything after inlining - seeing that
  `check.not_none(self._x)` is a null test, that a `Point` made and immediately read need never exist - is only
  possible in a compiler that can inline *anything* a profile says is the target, not just bodies that happen to be
  "pure".
- **Then scalar replacement.** The owner's answers to the escape-analysis questions of docs/46 (2026-11-09, recorded in docs/48) are standing: allocation
  is not observable; non-escaping non-frozen dataclasses count too; do not refuse classes merely because they
  support weakrefs; `__post_init__` that only reads fields is inlined; `dataclasses.replace` as an intrinsic is
  "absolutely worth it and possibly gamechanging". Phase 1 (direct construction, still allocating) exists; the rest
  waits for hir's graph.

### 2.3 Numeric performance is not the point

Numeric inner loops "already run in C, C++, Fortran or Rust" (docs/37). paal keeps unboxed int and float arithmetic
because whole programs contain some and because a typed graph gets it nearly for free - and a `numeric` and a `game`
benchmark suite are kept as regression checks. But **a result on a numeric loop is not progress**, and neither is a
result on any microbenchmark. Ten documents (24-33) were spent making a handful of arithmetic loops beat the interpreter
while glue code ran 3-10x *slower* than it; docs/37 is the correction. The scoreboards have each in turn been shown
too kind: loops, then glue microbenchmarks (docs/38-44), then small whole programs (docs/45), then one real program
(docs/48-58), then four (docs/61), then - still open - asyncio (docs/76) and the owner's actual processes, which
nobody but the owner can run.

The yardstick is **`bench real`** (`./python x/hirbench.py real` while hir is the subject): the four real programs,
against a **PGO+LTO** interpreter, with instruction counts (`x/hirdiff.py`) as the load-independent check.

### 2.4 Free-threaded only

Not a constraint that was accepted: the premise. A compiler written in Python running beside the program is only
tolerable when its threads do not take a lock the program needs (docs/00: with a GIL it "would be a non-starter for
real application latency"), and the programs it is for are multithreaded. The GIL build is permanently out of
scope; there is no dual-mode code.

What follows for generated code and the runtime, each learned at least once the hard way:

- A value read out of a shared object must be **owned** before use (`_Py_TryIncrefCompare`-style: take a reference,
  re-read, compare). Deferred ("tagged") references are safe only on a frame's visible stack or for objects the
  compiled code itself pins. A `NULL` stack reference is not zero bits.
- Reference counts are biased (this thread's count is a plain store; another thread's is atomic or queued). The
  inline expansion is: immortal? nothing. This thread's? store. Otherwise a cold call. Their order and layout are
  measurable (3.5% of cycles on real programs, docs/70-71).
- **Code that has settled writes nothing shared.** A per-call counter in compiled code cost 12x at 24 threads
  (docs/66). No always-on shared counters, no global lock on entry (the hook has been lock-free since docs/38).
- **No stop-the-world from the compiler, and no heap scans** (docs/63; the owner: "we need to not do heap scans if
  at all possible"). The compiler never walks the heap, all classes, or all functions, and never pauses the world
  to look something up: *running code hands the compiler what it needs* (the function, its globals, the class
  behind a recorded pointer) at a cold moment. Compiler-induced pauses went from 25.6% of a ballasted warm-up to
  1.5%. The one approved exception: the hookless mode's batched `vectorcall` swap, one stop-the-world for all
  waiting functions (and, by the owner, "stw in watchers is fine, but can even this be configurable?").
- Compiled code is never freed while a session lives (another thread may be in it). There are no safe points.
- The collector and `sys._current_frames` stop the world, see every frame, and may run at any allocation: whatever
  is on a frame must be valid then.

### 2.5 One CPython, pinned

paal supports **exactly one patch release** of the free-threaded build, 3.14.10 today, checked at build, at import,
by the generators and by the tests (docs/35-36). It reads CPython's private structs, calls its unexported functions
by address, transcribes its specialized instructions "guard for guard", and bakes in layouts read from the build
(`_rt.get_object_layout()`), never hard-coded in Python. A bump is a deliberate event - the `ref/cpython` submodule,
`paal/pyops`, regenerated tables, a dev-log entry - and there are no version ranges or compatibility shims.

### 2.6 Python, aggressively; a minimal C++ runtime

The compiler is Python because the project's wager is that a compiler people can change in an afternoon beats one
that compiles fast (docs/00: "make compiler development feel like Python development"). The owner's rulings
sharpened that over time:

- **The only native code is `paal/_rt`** (2026-11-10). C-style C++20, about 8,900 lines: entry (the eval-frame
  hook; a `vectorcall` entry), executable memory, planners that must read type internals atomically, and op-level
  helpers. It shrinks by generated code taking over hot shapes inline, not by rewrites. Adding a helper is fine
  when it buys coverage; a fast path that could be MIR should be MIR. No other compiled dependency: no LLVM, no C
  QBE, no external assembler. paal has no runtime dependencies at all.
- **The back end is ours and is Python**: `paal/pyqbe` (QBE ported, then - "it's time to start diverging from qbe
  proper", 2026-11-13 - made a Python program in its own right: 3.6x faster compiles with byte-identical output,
  docs/64-65) and `paal/pyasm` (an assembler for amd64 and arm64, checked against llvm-mc/gas). The interface
  between layers is data (MIR records -> pyqbe -> asm records -> pyasm), with the original text forms still
  supported and tested.
- **Self-application is an aspiration.** paal compiling paal is where "compile time" stops being a cost. So the
  compiler should be the kind of Python paal is good at.
- **The compiler shares the interpreter with the program, openly.** It imports the same modules, uses the same
  builtins, allocates from the same heap; its compile time, garbage and recursion depth are the program's. An
  attempt to wall it off (docs/75: a private copy of the builtins for the compiler's own modules, put there by an import hook) was built
  and removed the same day on the owner's order: "I consider that kind of import hook to be even more invasive than
  SetVectorCall, and having it present at all almost rules out using paal for my real codebases. We are openly and
  unapologetically a python jit in (almost all) python, of course we are sharing space with the running code, and
  again as we hope / aspire to run it on itself that's almost more of a feature than a bug." **Never add an import
  hook, a `sys.meta_path` entry, private builtins, or any separation of compiler from program.**

### 2.7 What "correct" means here

- **Sound, in the low-level sense, always**: no crash, no wrong value, no leaked or double-dropped reference on a
  well-behaved program. The owner (2026-11-09): "crashing or breaking refcounts is never acceptable", whatever the
  performance benefit. A rare crash is not something to live with (a crash once in a couple of hundred runs made hir "not sound by
  this project's own standard" until it was explained).
- **Faithful by default**: results, exceptions and their messages, tracebacks and line numbers, `locals()`,
  writes through `frame.f_locals`, `sys.monitoring`, pdb, signal handlers at the same instruction boundaries -
  as the interpreter. Checked by running CPython's own test suite under each engine (the soak).
- **Agreed slack**, recorded in `CAVEATS.md`: objects may be freed slightly later; allocation is not observable
  (fewer objects in `gc.get_objects()`); an `AttributeError` that nothing could see is not made; identity of float
  copies; a few more. A new difference is the owner's decision and goes in that file.
- **Not hardened against misbehaving programs.** The owner, 2026-11-18, after a day went into surviving a test
  that swaps `builtins.len`: "we seek to accelerate well behaved python written by adults, patching `len` is not
  that ... at the end of the day there will always be ways for bad users to trick / confuse the jit, and I
  absolutely do not care to try and cover every little base there, **ESPECIALLY** now or in the foreseeable future,
  long before we have found our justifying performance." When a failure traces to that kind of thing: say what it
  was, skip the test, move on.

### 2.8 What time is for

The same message set the priorities, and they stand: "I want to focus on work directly impacting the performance of
the generated code (and hygiene / scalability of said codegen, scalable as in can maintainably support more and more
optimizations in its emitted code) while retaining 'low-level' correctness."

1. The performance of generated code on glue.
2. The code generator's capacity to take more optimizations without becoming unmaintainable - which is what hir is.
3. Correctness as in 2.7.

Not: breadth for its own sake, robustness against abuse, warm-up polish, documentation for outsiders, numeric
loops, smaller or older processors. The owner, 2026-11-15: "do *not* worry about 'social' stuff like
howto's/readme's or presentability or whatnot yet (but that doesn't mean the code shouldn't be clean!) - we're still
'moonshotting' here, trying to strike gold with real perf numbers ... I'm *really* just chasing how fast we can get
*real* python on my relatively generous personal hardware (big zen2 + m4 max)." Those two machines - a Threadripper
3960X, whose small front end makes taken branches and code bytes cost, and an M4 Max, where instruction count is
what costs - are the targets; this container is neither.


## 3. The rules that follow

A list to check a plan against. Each has a reason above or in section 7.

| rule | since |
| --- | --- |
| Free-threaded CPython only; one pinned release (3.14.10t); internals used freely | docs/00, 35 |
| The only native code is `paal/_rt`; no compiled dependencies; pyqbe and pyasm are the back end | 2026-11-10 |
| Targets: Zen 2 and later (amd64 Linux), M4 and later (arm64, macOS and Linux). arm64 is as important as amd64 and cannot run here except emulated: every change must at least assemble for it, and must not use amd64-only tricks | 2026-11-08, -15 |
| **hir never depends on baseline.** Shared machinery is extracted to neutral packages (`paal/bytecode`, `paal/sites`, `paal/opinfo`, `paal/cpy`, `paal/mir`) for both; baseline keeps running untouched until the owner removes it. **Done, docs/83 (2026-11-19):** `paal.hir` imports nothing from `paal.baseline` and nothing that does, and `paal/hir/tests/test_independence.py` holds it there (direct imports, and everything reached through what it imports; one module is not followed - `paal/runtime.py`, the session's runtime, which runs every engine and is the only module between the two: docs/83 section 4 on what it still takes from the built-in tier). Never add an import that makes that test fail | 2026-11-18, -19 |
| **Inlined calls get no real frames.** Frame states with a parent chain; frames are made on the cold way out. Do not propose "cheap real frames" for inlined bodies | docs/73, 2026-11-18 |
| No import hooks, no isolation of the compiler from the program | 2026-11-18 |
| No hardening against misbehaving programs; skip the test | 2026-11-18 |
| No heap scans, no walks of all classes or functions, no stop-the-world on a compile path (tools exempt; the hookless swap and watcher callbacks are the agreed exceptions) | 2026-11-12 |
| Settled code writes nothing shared | docs/66 |
| Environment variables never change what the JIT does - only diagnostics output the owner asked for (`PAAL_DIAG`, `PAAL_DUMP`, `PAAL_COMMENTS`). An experiment's switch is an `install()` argument, removed afterwards | 2026-11-09 |
| A number is quoted only with the in-repo command that reproduces it, the machine, and the interpreter's build (PGO+LTO). If a tool disagrees with a scratch script, fix the tool | 2026-11-12 |
| Measure real programs before believing anything; microbenchmarks have mispredicted every time | docs/37, 45, 59, 70 |
| Soak (CPython's tests under the JIT) for any change to lowering, lifting, inlining or the runtime: quick per change, full per milestone | 2026-11-12 |
| Commit to master as you go; no branches; one-offs in `x/`; a dev-log document per block of work | 2026-11-15 |
| Records (`dataclass`, `NamedTuple`) over bare tuples for three or more fields; `CODESTYLE.md` otherwise | 2026-11 |
| Decisions that change what a program can observe, what an install does by default, or the calling convention between compiled functions are the owner's: ask, do not build (open ones: section 6.6) | throughout |
| When the owner is at the keyboard with results: discuss first; no code or long runs until the direction is agreed | 2026-11 |


## 4. Other systems, briefly

What paal takes from each and where it parts ways. Not deep; docs/73 has the long version.

- **CPython's specializing interpreter** (the thing to beat, and the main source). A PGO+LTO build of it is fast: it
  specializes instructions in place, pushes Python frames inside its loop with no C call, and runs from about
  240 KB of code. paal copies its specialized forms by name - `LOAD_ATTR_INSTANCE_VALUE`, `_METHOD_WITH_VALUES`,
  `_SLOT`, `_CLASS`, `_PROPERTY`, `CALL_PY_EXACT_ARGS`, `CALL_ALLOC_AND_ENTER_INIT`, `STORE_ATTR_*`, `FOR_ITER_*`,
  `CALL_ISINSTANCE`, ... - and goes past them where the owner's code needs it (enum-member class defaults, the
  plain-form method read fused with its `PUSH_NULL`, an inline "no" for `isinstance`, properties spliced, `super()`
  resolved to the method). It is also a free profile: 88% of specializable executions are specialized, and its
  inline caches give about 95% of what paal's own recording does (docs/70). **With an eval-frame hook installed it
  disables its own frame-pushing calls** (`_CHECK_PEP_523`), which costs every *uncompiled* function 15-17%.
- **CPython's copy-and-patch JIT**: does not support free-threaded builds; unrelated and unused. Its tier-2
  optimizer's use of dict watchers to make globals constants is where paal's watched globals come from.
- **HotSpot**: the shape (section 2.2). Taken: tiering on a profile, deopt discipline, hot/cold layout, inlining
  first, C2's deoptimizer rebuilding several interpreter frames from one compiled frame, scalar replacement,
  class-hierarchy-style dependencies (watchers instead of polled version tags). Not taken: C1 or a template
  interpreter - a cheap first tier pays only when the compiler is C++ and compiles in microseconds; here the host
  already ships a specializing interpreter and "emitting unoptimized baseline code loses on warm-up *and* on
  steady state" (docs/73). Also the other order of tiers: our interpreter already profiles.
- **V8**: Maglev is hir's closest model (a CFG of typed SSA with frame states, representation selection at joins,
  a mid-tier's ambitions). Sparkplug and JSC's Baseline are what `rote` would have to become to pay, and are
  rejected for the reason above. Sea-of-nodes (TurboFan) is rejected - ordering constraints everywhere in Python,
  and slow to build in Python; Turboshaft replaced it at V8 too. Property-cell and protector dependencies: taken.
- **Graal**: the precedent for a compiler written in the language it compiles; partial escape analysis with
  allocation sinking (Stadler et al.) is the design for records.
- **CinderX**: proof that stock CPython can host a serious extension JIT, and the model for reference-count
  insertion with borrowed references in an HIR. Not copied: it is C++ and built for production throughput; paal is
  built for changeability.
- **PyPy, LuaJIT, tracing JITs**: not the approach. Method-at-a-time fits how CPython calls; glue code's flat
  profile has no traces to find. PyPy's "materialize only at a guard exit or an escape" is the same idea as lazy
  frames and virtual objects.
- **Self** (Holzle, Ungar): type feedback, guarded receivers, and a callee specialized to *its caller's* types
  after inlining - not to its own polluted profile.
- **QBE**: the back end's design (SSA, spill then assign registers, a small instruction set). pyqbe inherited its
  limits - every call clobbers everything it knows about memory and all caller-saved registers; a bare `jnz` tests
  32 bits; a naive arm64 selector - and at least four of its bugs; all of these have been met and most fixed in pyqbe.


## 5. How the code got here

Medium detail: enough to know why each part of the tree exists and what it was for. Dates are 2026.

### 5.1 Charter and proof (docs 00-06, May-June)

docs/00 is the charter and most of it still holds: unmodified functions through the PEP 523 eval-frame hook,
free-threaded from day one, the compiler in Python, a narrow C kernel, background compilation, fail closed
(docs/26 later: "refuse, don't miscompile"), correctness before speed, observability everywhere. The first milestone was
`def f(a, b): return a + b` compiled to hand-assembled arm64. Within weeks the hand-rolled lowering was replaced
(docs/05-06): bytecode instructions described as **recipes** checked against CPython's `bytecodes.c` (`paal/pyops`
extracts, `paal/opinfo` holds them), lowered to **MIR** - a mirror of QBE's IL - and compiled by **pyqbe** and
assembled by **pyasm**, both in-tree Python. amd64 came with a target flip (docs/07).

### 5.2 The baseline tier: breadth (docs 07-23, July)

"Baseline" unrolls the interpreter one instruction at a time with **all state in the real frame** ("eager
localsplus": the operand stack and locals live in `frame->localsplus`, exactly where the interpreter keeps them).
That choice made branches, exception handlers, GC safety, tracebacks and leaving for the interpreter trivial - at
any instruction boundary the frame *is* an interpreter frame - and is also exactly why the tier is slow. Breadth
went from 18.6% of the project's own code objects to 96% (87 opcodes; docs/15, 21). Lessons from this era that
never stopped being true: replacing the evaluator means doing its whole job (frame teardown, the frame chain,
`instr_ptr` - each skipped once, each a leak or a latent use-after-free); generated code calls CPython's exported
functions directly; per-code state lives in `co_extra`, never in a table that keeps code objects alive.

Then the optimizing ideas arrived as *modes of the same lowering*: type feedback recorded by baseline (docs/16), a
register-resident operand stack (17), a guarded int fast path with the generic op as fallback (18-19), a method
inline cache (20), **deopt to the interpreter** at any instruction boundary via a sentinel return (22), and the
"optimizing tier" carved out as a second compile of the same code with a different policy (23). Docs 18, 19 and 23
each say a typed middle IR is needed. It was not built for four more months.

### 5.3 The numeric detour (docs 24-33, July)

The optimizing tier was 1.5-3.5x *slower* than the interpreter on three arithmetic loops (docs/24: the baseline is
call-bound). Unboxed value forwarding, inlined guard shims, loop-carried unboxed locals, float support, and
speculative inlining of *pure* methods with the loop carry extended across the inlined call brought all seven under
the interpreter (0.17-0.67x, docs/33). Every exit from a "carried" region that was not accounted for was a silent
miscompile, found one at a time (unbound locals, `break`, a raising generic op, the back-edge check). This era left
the mechanisms docs/73 later counted as five partial reinventions of SSA: the virtual stack, the loop carry, float
locals (docs/48; int locals joined them in 58), inline scratch frames, and the forwarding of frame slots.

### 5.4 Platform and pin (docs 30-36, July-November)

First run on darwin-arm64 since the optimizer: 27 failures from one assembler immediate bug (and a second, latent), hidden for months by
amd64-only testing, turned into timeouts by a compile thread that died silently (docs/30-31; a compile crash now
leaves the running code running and records its traceback). The CPython pin moved to 3.14.10 and became enforced
everywhere (35-36). Recursion guards and a dangling `tstate->current_frame` in the hook: bugs "correct under
interpreted callers, fatal under jitted ones" (32, 34).

### 5.5 Re-aimed at glue (docs 37-49, November 8-9)

docs/37 is the turn: the target is glue, the scoreboard was wrong, the JIT was 3-10x slower than the interpreter on
attribute reads and method calls. In two days: a lock-free hook, a first IR layer for runtime ops (`paal/cpy`:
reference-count and stack-reference operations as macros expanded late), attribute and method caches for ordinary
classes, cached globals, direct calls, slot reads, every common call shape, attribute stores, iteration fast paths,
nested inlining - nearly all "one of CPython's own specializations, transcribed". Microbenchmarks (`glue`, `glue2`)
went under the interpreter; ten small whole programs (`game`, docs/45) were at parity; usability was made real
(exceptions, tracebacks, `with`, pdb, `f_locals`: docs/41). docs/46 is the escape-analysis design note; docs/48 records the
owner's answers. The first real program (docs/48-49) ran at 818 us a request against the interpreter's 482.

Soundness lessons of the era: "re-run the whole call" as the deopt for an inlined body forces **purity** (an impure
body would run its effects twice, docs/40) - the origin of the wall hir exists to remove; off-frame deferred
references must be strong; a visible slot must be overwritten before its old value is closed; deopt hands state to
the interpreter, so mirror it exactly (tagged `lasti`, thread-local bytecode offsets).

### 5.6 The real program (docs 50-58, November 10-12)

The HTTP server, in order of what turned out to matter:

- Attribute forms (docs/50-53): generic reads fell from 31 million a minute to 92 a request **and the request barely
  moved**.
- Compile throughput (52-54): 96% of compile time is pyqbe+pyasm and linear in IL; a hot/cold split of the
  reference-count expansion cut IL 42%; subprocess compile workers made the process warm four times sooner.
- "The call is the cost" (53-54): known calls, constructor splices, direct C calls, elided `AttributeError`s,
  `super()` - and above all **hot/cold block layout** (472 -> 407 us; its first measurement was a false null because
  the hint never reached the machine code). First time under the interpreter: 0.92x, and 0.88x by the end of docs/54.
- "Where the time is" (55): generated code was a quarter of the request; measuring time rather than emitted code
  found plain defects. **Watched globals**: a dict watcher keeps a word per global, read with one load.
- "Where the code lives" (56): a megabyte of code per request, but code size was not the bottleneck; a huge-page
  code arena was (3.5%).
- IL and asm as records instead of text between the layers (57-58); int locals (58), where **a bare `jnz` on a
  64-bit mask** was found to have dropped deferred locals 32-63 since docs/48.

### 5.7 Honest numbers, and other people's tests (docs 59-65, November 12-13)

- docs/59: the owner could not reproduce "faster than the interpreter". `bench real` had been printing first-tier
  code in both columns since it was written (docs/48) while quoted numbers came from a private script. Every column now has its own
  process and its own settling.
- docs/60: an ABC's `isinstance` answers remembered, guarded by `_abc`'s own invalidation counter (the owner's
  suggestion; the cache had been held back for a semantic gap).
- docs/61: three more real programs (a third of one was in frames paal did not compile): **generators, coroutines
  and async generators compiled** in both tiers. The warm-up curve measured. And `paal.tools.soak`: CPython's own
  test suite, run under the JIT and compared - which immediately found a double close in `f(*args, **kw)` that
  paal's whole suite and its fuzzers had passed since the op was first compiled (docs/62).
- docs/62: the calls that stayed calls, counted, and the inliner's own reasons removed. A splice is a bet and
  needs evidence; silent guard misses had hidden dead optimizations.
- docs/63: nothing is searched for - no heap scans, no stop-the-world from the compiler.
- docs/64-65: pyqbe stops tracking QBE's C; 3.6x faster compiles with identical output; per-compile state, no
  cyclic garbage.

### 5.8 rote, and the reference that was wrong (docs 66-72, November 13-16)

- docs/66: **rote** - "a separate jit ... as close to an unrolled version of the optimizing ceval interpreter loop as
  we can get" (the owner's brief), reading the interpreter's live inline caches. Claimed 0.91x.
- docs/68: **the interpreter everything had been measured against was not a release build.** pyenv's default is
  plain `-O3`; a PGO+LTO build's eval loop is 1.55x faster. The optimizing tier's 0.52x became 0.64x; rote's 0.91x
  became 1.13x. (`DEVELOPING.md` has the build recipe and the checks.)
- docs/67, 69: register-allocation work and a shared back-end pass brought rote to 0.94x on microbenchmarks and
  the optimizing tier from 0.64x to 0.60x.
- docs/70: on **real** code rote loses (1.02-1.26x) and the optimizing tier wins by less than its instruction
  count says (0.77-0.94x of the time for 0.56-0.84x of the instructions). On Zen 2 the front end starves: in code run twice a
  request the cost is taken branches and indirect calls, not instruction count. The hook's 15-17% tax on uncompiled
  code is the only reason a compile-everything tier exists, and both such tiers lose. Experiments on a branch
  (since abandoned as branches): hook-free entry, compiles fed from the interpreter's caches.
- docs/71: on the owner's M4 the front-end loss vanishes and three programs are still only 0.80-0.96x: **the limit
  is work, and the work is frames.** The purity rule refuses 50-86% of plain calls that were not spliced.
- docs/72: one unspliced call, dissected: 421 instructions, 221 of them the runtime making, entering and tearing
  down a frame - "eight questions whose answer was yes the last ten million times". Merging the runtime functions
  saved nothing, to the instruction. Proposed and **not built** (three questions put to the owner, still open): the
  frame made by the callee through a second, direct entry (about 75).

### 5.9 hir (docs 73-78, November 17-18)

- docs/73 (three files): two independent assessments. They agree on the diagnosis - values and facts die at joins,
  at calls, and even at successfully inlined calls; purity is the wall; the right fast-path mechanisms sit in the
  wrong compiler architecture. They differ on the remedy (evolve the optimizing tier / a greenfield engine). The
  owner chose the greenfield engine: **`paal/hir`**.
- docs/74: ground broken in six hours. The structural decision that made it possible: **"an instruction is typed
  or it is itself"** - anything the graph has no instruction of its own for is a `Generic` node, the bytecode
  instruction lowered the old way on a frame put in order first. Coverage of every opcode from day one, no region
  that must qualify as a whole. Hosted on the hook first; `install(engine='hir', hookless=True)` runs with no
  eval-frame hook (entry through each function's `vectorcall`, swapped in batches under one stop-the-world; hotness
  through `sys.monitoring`'s PY_START). Two call-target validity bugs in the old tier fixed first (a spliced body
  kept running after `f.__code__ = ...`; a replaced vectorcall ignored).
- docs/75: the rare crash docs/74 ended on, traced to the *compiler* calling `len` while a CPython test had
  `builtins.len` patched. The "isolation" built in response was removed the same day (section 2.6). What stands:
  the debugging rule (diff the failing run's own compiler output), `paal/utils/enum.py`, a real `classmethod`
  subclass bug fixed.
- docs/76: hir level with the built-in tier on real programs - by handing it more of that tier's plans. A first
  graph pass (unbox hoisting; nothing on real programs). **The asyncio finding**: interpreter 1.18 ms, built-in
  1.00x, hir 1.04x, hookless 1.12x, and twice as slow as the interpreter while warming up - "the frames *are* the
  workload".
- docs/77: the owner's three corrections (section 2.6-2.8, and the two hir rules of section 3), and the
  recognition that **the purity wall and hir's dependence on baseline are one thing**: a `Generic` needs a real
  frame, an inlined body has none, so an inlined body may hold only typed instructions. Shared machinery moved out
  of baseline (`paal/bytecode`, `paal/sites`). Measured: without baseline's spliced bodies hir would be up to 20%
  behind.
- docs/78: hir takes its own sites. Storms name their instruction instead of costing the whole function (46 on
  http_ping; hir had quietly handed a fifth of that program to the built-in tier). Raises that are never made
  ("landings"). hir's own call-out and landing pads. Attribute reads of every shape, stores, deletes, closure
  cells, globals, `type(x)`, `isinstance`. **82 / 78 / 78 / 73% of executed bytecodes are hir's own instructions**,
  and hir is ahead of the built-in tier on all four real programs by 2-4%.

### 5.10 The tree today

| package | what it is | lines (tests) |
| --- | --- | --- |
| `paal/_rt` | the C++ runtime: hook, vectorcall entry, code memory, planners, helpers | 8,900 |
| `paal/pyops`, `paal/opinfo` | CPython's instruction definitions extracted; 99 opcodes as recipes over values | 6,000; 6,900 |
| `paal/bytecode` | decoding, exception tables, naming - shared by all engines | 550 |
| `paal/sites` | site caches and planners (attributes, calls, operators, records, handlers) - shared | 1,500 |
| `paal/cpy` | CPython's object protocol as MIR macros (stack references, reference counts), expanded late | 1,800 |
| `paal/mir` | the machine-level IR handed to pyqbe; compile workers | 1,300 |
| `paal/pyqbe`, `paal/pyasm` | the back end: optimizer and code generator; assembler (amd64, arm64) | 20,500; 8,100 |
| `paal/baseline` | the built-in engine: first tier + optimizing tier. Frozen; to be deleted | 9,200 |
| `paal/rote` | the interpreter unrolled from its own caches. Reference and instrument | 4,300 |
| **`paal/hir`** | **the engine being built**: `ir`, `lifting`, `passes`, `lowering`, `profiles`, `runtime` | 6,800 (4,700) |
| `paal/tools` | `bench`, `bench_real`, `soak`, `footprint` (single-step counter), `bench_pyqbe` | 3,000 |
| `paal/utils` | small libraries the compiler uses (`check`, dataclasses, enum, collections) | 8,600 |
| `paal/tests` | the built-in engine's suite, also run under `--engine hir [--hookless]` | 21,000 |
| `x/` | one-offs and measuring tools (`hirdiff`, `hirweights`, `hirstorms`, `hirbench`, `asyncbench`, `a64/`, ...) | |


## 6. Where it is going

*(docs/79, written the same night, did the first three steps of 6.4 in part: calls and one-call instructions are
hir's own, and a spliced body need no longer be pure. It changes "as built" and "not built" in 6.3 and the list in
6.4 - read it next. The diagnosis, the design and the rules here stand.)*

### 6.1 The diagnosis hir answers

The built-in optimizing tier has the right fast paths - type and shape guards, inline-value and slot loads,
watched globals, biased reference counts inline, unboxed arithmetic, spliced bodies, deopt to the interpreter. What
it lacks is a place where they *meet*. It is one 6,000-line pass from bytecode straight to MIR plus 2,000 lines of
side tables keyed by bytecode offset; each optimization that keeps a value out of the frame (the virtual stack, the
loop carry, float and int locals, the inline scratch frame, frame-slot forwarding) is a separate mechanism that works on one syntactic
shape and is a barrier to the others. So **a fact lives until the next seam**:

- *A join.* `(x + y if flag else x - y) * z` on floats: each arm boxes its double so the join can find an object;
  the tail unboxes it again. Writing the tail out twice by hand saves 38 instructions and a box (docs/73, `edge`).
- *A call to a helper with other callers.* `twice(x): return x + x` called with a float by one caller and a string
  by another: the inliner consults `twice`'s own mixed profile, calls it impure, and the float caller boxes and
  makes a full call. The hand-inlined version is 66 instructions (docs/73, `twice`).
- *Even a call that is inlined.* `o.same(x)` spliced: 85 instructions, no C call - and it still writes callable,
  receiver and argument into three frame slots, reads them back, clears them and juggles reference tags. The
  callee's frame is gone; the caller's side of the calling protocol is not (docs/73, `same_caller`; 79 in docs/72).
- *The worked example*, docs/73 section 3.1: `for x in xs: s += x.total()` with `total` returning
  `self.qty * self.price`. Every optimization the tier has fires - and each trip is about 180 instructions with two
  allocator calls: the running sum is boxed every trip because a method read is not transparent to the virtual
  stack; the inlined product is boxed at its `RETURN_VALUE` because an inlined call must produce an object; the
  receiver's type and shape are checked three times within thirty instructions because each guard expands early
  into a diamond with a call on the cold arm, and to QBE a call on any path clobbers everything; the list
  iterator's invariants are re-proved every trip. A compiler that could see all of it at once needs about twenty.

The second half of the diagnosis is **purity**. An inlined body has no frame, so when a guard inside it fails the
old tier re-runs the *whole call* in the interpreter - sound only if the body did nothing observable before the
guard. Hence `plan_is_pure`, extended one shape at a time for two weeks, and still refusing 50-86% of the plain
calls that stay calls on real programs. And a call that stays a call is 221 instructions of frame.

### 6.2 hir as designed (docs/73-hir-assessment-and-design.md)

One sentence: **lift bytecode to a typed SSA graph in which every point where the interpreter may have to take over
carries the interpreter's state as values; inline by splicing graphs; optimize by passes over the graph; make real
frames only on the way out.**

- **The graph**: a flat CFG of basic blocks of SSA instructions (not sea-of-nodes). Each value has a *type* (what is
  known: exact class, compact int, constant, ...) and a *representation* (how it is held: a stack reference, an
  owned or borrowed object, a 64-bit int, a double, a flag, or - later - a virtual object that does not exist).
  **Conversions are explicit instructions** (`BoxInt`, `UnboxInt`, ...), so `Unbox(Box(x))` cancels wherever the
  two meet - across blocks, through loop phis, across an inlined return. That one rule is what the loop carry, the
  float locals and the int locals each implemented a corner of.
- **Frame states**: every instruction that can leave, raise or be observed has a `FrameState` - code, bytecode
  offset, each local and stack entry as an SSA value, how to resume - *and a parent*: inside an inlined callee the
  parent is the caller's state at the call, with the action "resume after the call". Passes may unbox, drop loads
  and virtualize freely as long as every value a live frame state names stays computable.
- **Inlining is graph splicing with no purity rule.** A callee may store attributes, allocate, loop, raise and
  catch, call further. On the fast path no frame is pushed, arguments are SSA values, the return is a phi that
  keeps its representation.
- **Multi-frame lazy deopt.** At a failed guard in a chain of inlined bodies F0 -> ... -> Fk: a cold stub spills
  registers and calls one runtime function with a descriptor; the runtime boxes numbers, materializes virtual
  objects (the same object for every slot that names it), rewrites the root frame in place, **pushes real frames
  for F1..Fk** with `instr_ptr` at each waiting `CALL` and at the exact instruction in Fk, and runs the interpreter
  on Fk, then on each caller as its callee returns (or with the exception, so handlers and tracebacks behave).
  Effects before the guard are never re-run. This - not a cheaper real frame - is what lifts purity.
- **Where real frames exist**, then: on the cold leaving path; around a call-out that is not inlined (CPython
  walks `tstate->current_frame` for tracebacks, `sys._getframe`, the collector - while foreign code runs the frame
  must be there; inside an inlined body that is a lazy materialization point); and for calls that stay calls.
- **Effects per instruction** (reads type / inline values / slots / sequence items; writes each; touches a
  reference count of a type with no finalizer; allocates; leaves; calls Python), so a guard stays proven across
  everything that cannot disturb it. This is the answer to QBE's "a call clobbers the universe".
- **Passes**, small and separately testable, in order: inlining; canonicalization and type propagation
  (re-specializing a spliced body to its caller's types - the `twice` case); guard and load elimination over the
  dominator tree; loops (preheaders, hoisting iterator and shape checks - "a bare pointer loop" over a list when
  nothing in the body can disturb it); partial escape analysis with allocation sinking (docs/46's records, bound
  methods, `*args` tuples); reference-count elision (borrow from a dominating owner, cancel pairs, sink to cold
  paths; read small ints and thread-local objects with no count at all).
- **Watchers instead of polled versions.** Type, function and dict watchers feed an assumption registry; a compiled
  unit has one `invalidated` word, set by the watcher, checked at entry, after every call that is not inlined, and
  on back edges. No code patching. (Watched globals are the part of this that exists.)
- **Back end**: cold calls that preserve registers (78% of static calls in optimized code are cold, yet each
  costs the hot path all nine caller-saved registers); calls relative to the code arena instead of
  `movabs; call *reg`; a small cache for megamorphic sites.
- **Lifecycle**: tier 0 is the *unhooked* interpreter at full speed, whose inline caches are the profile; hir is
  the only compiler; entry is through each function's `vectorcall` and, between compiled functions, a direct entry.

### 6.3 hir as built (docs/74, 76-78; `paal/hir`, 6,800 lines)

Read `paal/hir/__init__.py` and the header of `lifting/lifter.py` first. What exists:

- **`ir/`**: `ops.py` (some forty instruction classes; an op declares `ARG_REPS`, `LEAVES`, `MEETS`), `graphs.py` (blocks,
  terminators, `Dispatch`), `states.py` (`FrameState`), `reps.py` (four representations: `ref`, `int` - compact,
  magnitude under 2^30 - `float`, `bool`), `verifying.py`, `printing.py`. Imports nothing of the runtime or MIR.
- **`lifting/`**: `lifter.py` abstract-interprets the bytecode into the graph, with phis at joins and loop heads;
  rule families plug in through `rules.py` (`Lifting`): `attributes.py`, `calls.py`; `tracking.py` holds the
  lifter's stack entries and state. Invariants: locals are in the frame *except those pending* (a local held as a
  number gets its object before anything can look; the object is the one the interpreter would have made);
  the operand stack is virtual until an instruction needs it in the frame; an object is given up on a path of its
  own where that can run Python.
- **`Generic`**: any instruction with no typed form is *itself* - lowered by the embedded baseline lowering
  (`class _Host(_Lowering)` in `lowering/mirlowering.py`) on "a frame put in order" first. This is what gave full
  coverage on day one, and it is **seam 2**, to be removed.
  **Removed, docs/82 (2026-11-19):** `Generic` is hir's own rule (`paal/hir/lowering/generic.py`: the
  instruction's recipe run on the frame, the plain form). `_Host(_Lowering)` remained as scaffolding only - the
  builder, the frame's bookkeeping, a generator's ends - the one name left in `test_independence.py`.
  **Gone, docs/83 (2026-11-19):** the scaffolding is hir's own (`Lowerer` makes its builder and frame; the ends
  of a block - raise, reraise, yield, send - are `paal/hir/lowering/ends.py`). **hir imports nothing of the
  built-in tier's.**
- **Plans**: where the built-in tier has a site plan hir has not made its own (known calls, C calls, its spliced
  bodies and getters, operator fast paths), hir asks that tier's planner (`baseline.codegen.codegen(plans_out=)`)
  and lowers the `Generic` under that plan. **Seam 1**, to be removed. Ten imported names in all, pinned by
  `tests/test_independence.py`.
  **Removed, docs/82:** hir plans for itself (`runtime.compiling.plan_sites`, over `paal/sites`). With the two
  seams went the built-in tier's fast paths at the instructions hir leaves as they are, by the owner's leave
  ("even if it results in a temporary perf loss"): at docs/82's end 5 to 8% on http_ping, marshal and
  sql_render and **22% on json_stream** (hir behind the built-in tier there), after four forms came back as
  hir's own. Time all four programs, always. docs/82 section 3 lists what is still the plain form - that
  list, by cost, is the next work (the owner, 2026-11-19: not to be started unasked; docs/83 section 5).
- **Tiers and profile: hir's own, docs/84 (2026-11-20).** Until then a hir session ran the built-in first tier
  for every function (its code recorded the profile hir compiled from) and handed the built-in optimizing tier
  whatever hir refused. Now every compile of a session is hir's: a first tier (every instruction as itself, or
  typed where the interpreter's own specialization already said the operand types - a hint taken until it is
  wrong once), which records into a store of hir's own, and the optimizing tier made from that. A tier is a
  policy in a table (`paal/hir/runtime/tiers.py`); a kind of profiling is one module
  (`paal/hir/profiling/kinds/`); what a compile is made from is one record (`runtime.compiling.Inputs`). What hir
  cannot compile goes to the interpreter (first tier) or keeps its first-tier code - never to another engine.
  The built-in engine is one engine among others (`paal/baseline/engine.py`, named in `paal/engines.py`): a hir
  session loads no module of `paal.baseline`. The owner, 2026-11-20: "I want hir to be free to control and
  implement and deprecate and remove its own profiling desires"; and on structure: "hackable and composable ...
  centralization of concerns ... minimizing the number of files/places in code I'd have to touch to wire up a new
  kind of profiling". Read docs/84 before touching any of it.
- **The performance block began, docs/86 (2026-11-20).** `x/hirdiff.py json_stream` showed the whole gap to the
  built-in engine there was NamedTuples made through the general call; `CallRecord` (made in place), `StrEqual`
  (two strs compared, a flag) and `GuardEmptyDict` (`f(*args, **kwargs)` with no keywords makes no dict) took
  json_stream to 0.821x and sql_render to 0.949x of where they were. `paal/baseline` stays - the owner: "keep it
  running and happy for the foreseeable future". The wrapper splice (docs/81 section 9) is approved and needs a
  closure's body spliced first (docs/86 section 4).
- **Parity with the built-in engine, docs/87 (2026-11-21).** `x/hirforms.py` (new: what the graph has for each
  instruction a request executes, the typed ones too, and why a body was not spliced) showed hir had no typed
  subscript, a truth test only of a bool, and several kinds of call it knew the callee of and made the general
  way. Eleven forms and four things about spliced bodies later hir executes 0.85x to 0.96x of the built-in
  engine's instructions a request on the four programs (it began the block at 0.94x to 1.03x), takes 0.82x to
  0.90x of its time, and 0.85x to 0.94x of its own at the block's start. A function keeps at most sixteen locals
  as machine numbers, and a way out gives each its object by a call of the runtime's (a seventy-local loop was
  421 KB of code). **The wrapper splice**: a closure's body is spliced (its first step); `*args`/`**kwargs` as virtual
  values is NOT built, and should not be before the owner answers docs/87 section 8 - the wrapper's point is a
  call-out, a call-out from a body needs the body's frame (docs/73), and the frame needs the real tuple and dict.
  `make check` (flake8, ruff, mypy) is the commit gate, `make fix` before it. A full soak found CPython's
  `test_queue` `test_reentrancy` failing under the JIT: a cycle's `__del__` run by a collection on the compile
  thread, beside the test's loop (CAVEATS.md; `x/finalizerthread.py` fails the same way with no JIT) - it is in
  the soak's `KNOWN`. What is next is docs/87 section 11 - run `x/hirdiff.py` and `x/hirforms.py` before choosing.
- **Typed today**: int and float arithmetic and comparisons, truth tests, `is None`, locals, constants; attribute
  reads off instances (inline values, `__slots__`, class defaults behind instance values, NamedTuple fields, class
  constants through `self`), off classes (`Color.RED`, `Config.make(x)`) and off modules; method reads in both
  bytecode forms; attribute stores and deletes; closure cells; globals (a definition - function, class, module,
  builtin - is a guard on a watched word and then a graph constant; other globals are one load); `type(x)`;
  `isinstance` (exact type inline, then the remembered-answer helper); jumps on None. Since docs/87: truth of a
  list, tuple, str, bytes, dict, int and None (`Truth`); `x[i]` of a tuple, list or str by an int (`Item`);
  `isinstance` against a constant class or tuple of classes with the answer kept at the site; `super().m(...)`;
  a dataclass made in place (`CallRecord dataclass`, also omlish's shape); `obj.__dict__['name']`; a method read
  off a type with a lazily made dict (`io.StringIO`); a closure's free variables in a spliced body.
- **Leaving**: a typed instruction that fails puts the frame in order on a cold path and returns the deopt sentinel;
  the interpreter continues at that instruction (the runtime's deopt of docs/22). **Single frame only.**
- **Two frame modes**: by default hir wagers that nothing takes a *frame object* while its code runs
  (`GuardNoFrameObject` after anything that ran Python) and keeps values out of the frame; `observed` mode keeps
  the frame current instead. In observed mode the stack is re-read from the frame after anything that may have run
  Python - so **a call-out instruction must sync the whole stack on every path and push nothing that exists only
  as an SSA value.** (Forgetting this was a bug caught by `check`'s observed compile.)
- **Storms name their site** (docs/78): code that leaves 64 times is recompiled with the instruction it left at
  lifted as itself (`despecialize`); up to 4 storms and 16 sites a function before it is handed over. Metadata
  says which (`storms`, `despecialized`, `frame_guards`, `site_leaves`); `x/hirstorms.py` prints them.
- **Landings** (docs/78): an attribute read or delete whose absence a handler catches *and cannot see*
  (`except AttributeError: pass`) goes on past the handler's match without the exception being made.
- **hir's own call-out and landing pads** (`Emitter.call_out`, `raised`, `consumed`, `land`, `meet` in
  `lowering/rules.py`): how an instruction of hir's own calls something that may run Python or raise. Attribute
  stores and deletes, `isinstance` use it. Calls of functions do not yet.
- **Spliced bodies**: only *pure, all-typed* bodies under 48 instructions, spliced by the lifter itself
  (`tracking.Inline`) - the purity wall, rebuilt. Everything else that is inlined today is the built-in tier's
  spliced body through seam 1.
- **Passes**: the interface and one pass (`hoisting.py`, unboxes out of loops). Nothing on real programs.
- **Hosting**: `install(engine='hir')` runs the built-in *first* tier to record the profile, and tier-up requests go
  to hir. `install(engine='hir', hookless=True)` has no eval-frame hook (`paal/hookless.py`): counting through
  `sys.monitoring`, entry through `vectorcall`, swapped for all waiting functions under one stop-the-world.
  Generator and coroutine bodies are the interpreter's there - **hookless is not ready for async code** - and a
  hookless session cannot be followed by a hooked one in the same process.
- **Not built**: frame-state parents and the multi-frame rebuild; inlining as a pass; canonicalization, guard and
  load elimination, reference-count passes; escape analysis; the assumption registry (beyond watched globals);
  owned/borrowed/virtual representations; register-preserving cold calls, arena-relative calls; direct entry;
  profile from the interpreter's caches.
- **Testing**: `paal/hir/testing.check(fn, typical, others)` compares against the interpreter on typical and
  guard-breaking arguments, then recompiles with each leaving instruction forced to leave, each side path forced,
  and in observed mode. 239 tests; the built-in suite runs under `--engine hir` (and `--hookless`).

What remains generic, as a share of the bytecodes one request executes (docs/78, `./python x/hirweights.py`):

| | http_ping | marshal | json_stream | sql_render |
| --- | --- | --- | --- | --- |
| typed by hir | 82.0% | 78.5% | 78.2% | 73.1% |
| generic, no plan ("bare") | 6.2% | 11.0% | 6.8% | 14.0% |
| known calls | 2.0% | 1.2% | 1.1% | 3.1% |
| C calls | 1.3% | 1.0% | 2.4% | 2.8% |
| the built-in tier's spliced bodies and getters | 2.5% | 1.2% | 0.1% | 0.1% |
| builtin calls (`len`, weakrefs, ...) | 1.5% | 0.8% | 0.1% | 1.1% |
| operator fast paths | 0.7% | 0.5% | 4.1% | 1.3% |
| the rest (`__call__`, record constructors, `super`) | 0.4% | 0.1% | 0.8% | 1.1% |

**"Typed" is not "fast".** hir at 82% typed is 3% ahead of the built-in tier, because typed instructions so far
reproduce that tier's fast paths one for one. The share measures how much of the program the *passes* will be able
to see. The speed is in section 6.4's steps 3 to 5.

### 6.4 The order of work (docs/77 section 5, as it stands after docs/78)

1. **Calls as hir's own instructions**: a C function, a known Python function, `len` and the other planned
   builtins - through hir's own call-out, with the frame handling hir's. After this nothing under a plan of the
   built-in tier's is left but its spliced bodies.
2. **hir's own generic leaf, from `paal/opinfo`.** The 99 opcodes are already described as recipes over values
   (borrow this, call that helper, steal the result, close those, may it raise). One translator from recipe to
   graph instructions - not 99 lowerings - gives every remaining opcode a form hir lowers itself. Measure:
   `./python x/hirgeneric.py` at 0. Then `_Host` is deleted and seam 2 is gone.
3. **Inlining as designed, and seam 1 out.** Parents on frame states; the frames rebuilt in `_rt` on the way out;
   inlining as a pass over graphs with no purity rule; the lifter's own splice and the request for baseline's
   spliced bodies both removed; hir plans from `paal/sites` itself; `test_independence`'s list empty. Where it
   pays first is known: 15 of http_ping's 27 remaining storms are spliced bodies whose cold path is taken (the
   first use of a lazy value), where today's answer is to re-run the whole call in the interpreter.
   Measure: docs/77 section 4's table (hir without baseline's bodies: 1.23x / 1.08x / 1.02x / 1.01x of that tier).
4. **The passes**: box/unbox cancellation, type propagation into spliced bodies, guard and load elimination,
   reference counts, loop hoisting. Gate: the `sum_totals` loop with no `PyLong_FromSsize_t`, no interior
   reference-count write, one shape check, iterator checks in the preheader. docs/73's six probes
   (`edge`, `twice`, `same_caller`, `store_caller`, call-target validity, scalar replacement) become tests.
5. **Escape analysis** for records, bound methods and argument tuples, on the graph (the owner's answers to docs/46 stand).
6. **Back end and call boundary**: register-preserving cold calls, arena-relative calls, a megamorphic site
   cache; watchers and the invalidation word in place of polled versions.

1 and 2 come before 3 because an inlined body can hold only what hir lowers itself. Each family: tests with
`check` in the small, the four `x/hirdiff.py` runs **before** committing, a quick soak, arm64 under emulation for
the families touched; a full soak per step.

### 6.5 Calls that stay calls, and asyncio

Separate from inlining, and not to be run together with it (my mistake in docs/76, corrected in docs/77): some
frames are real by nature - a megamorphic call, a recursive one, a call into code not yet compiled, **and every
coroutine and generator**. Entered through the runtime such a frame costs 221 instructions that are none of the
callee's work (docs/72); a generator resume costs 360 against the interpreter's 290; `await` of a coroutine 1,442
against 1,295 (docs/76). On asyncio that is the whole result: the JIT halves the bytecode work and gives it all
back in frames.

docs/72's proposal - **the frame made by the callee**: a compiled function gets a second prologue, reached directly
from a compiled caller that has guarded the callee, which checks what must be checked once and builds the frame in
line (about 75 instructions; then direct resume of generators; then `SEND` without leaving compiled code). **It
is not built, and whether to build it is the owner's decision** - three questions in docs/72 section 7 (what stands
in for the eight per-call tests and how long an entry word may be trusted; whether directly entered calls go
uncounted; whether it soaks behind an `install()` switch). Do not start it, and do not present it as hir's next
step, without their answer. It is not the current priority; inlining is.

### 6.6 Decisions that are the owner's, open as last recorded

- The callee-made frame and direct resume (docs/72 section 7, three questions). **Answered 2026-11-19: approved**,
  as proposed, behind a temporary `install(direct_entries=True)`; entries other than a function's start deferred
  (docs/79 section 8 has the answers). **Built, docs/80, and not a win**: a call that stays a call is 48 to 85
  instructions cheaper, a request 1.5 to 5% fewer instructions - and http_ping takes 5% *longer*, the other
  programs the same. The switch stays off until that is understood (docs/80 sections 10, 11); the owner's M4
  passes its tests. Since docs/80 a change to generated code is judged by time on an idle machine and by the code
  a request executes from, not by instructions stepped.
  **Understood, docs/81**: the time went at the call sites - questions asked in line at each made a request
  execute from 833 more cache lines of generated code. With the questions inside two shared entries direct
  entries are level, not faster, and stay off. What came out of it is the rule everything after is judged by
  (docs/81 section 2): on the real programs hir runs at about one instruction a cycle, and a 64-byte line of
  generated code a request passes through costs some fifty cycles where an instruction costs a third of one.
  `x/hirlines.py` says which instructions of hir's graph those lines are (docs/81 section 10: the embedded
  lowering a fifth, guards a sixth, calls an eighth, giving references up a twelfth - after its layout, the
  first thing the table found, took 6.5% off http_ping); that table, not a count of instructions, is the list of
  what to do next.
- Whether the hook-free session becomes the default, and what async needs first (generator slots are not wrapped;
  docs/70 section 10, docs/74). Per the owner, hook-free work is discussed before it is built.
- Retiring the built-in first tier as hir's profile source in favour of the interpreter's own caches (docs/70
  experiment; code only on an abandoned branch).
- Inline caches in the first tier: shelved by the owner (2026-11-13), who wants to experiment later.
- When `paal/baseline` is deleted: only on the owner's word.
- Watcher stop-the-world as a per-program knob (asked for, designed in docs/74 section 9, not built).
- The re-tier policy that depends on wall-clock compile time (`_RETIER_MAX_COMPILE_S`; a size-based one changes
  which functions are re-tiered - docs/72).
- From docs/56, 58 and 59: the default reference-count expansion policy (compile time against request time), float-copy
  identity, what a bare `install()` enables. Check their status before assuming either way.

### 6.7 Known open defects, as last recorded

A virtual-timer signal test that fails now and then under load in every mode (unexplained); the docs/42 flake
(`test_deopt_inside_a_handler_reraises_in_the_interpreter`); a deep generator chain resumed natively (xfail);
a finished frame's `f_lineno`; property reads under the hook; deep recursion uses 144 bytes of machine stack a
level (`CAVEATS.md`); pyqbe's amd64 if-conversion fails a check on about one random program in six (a refused
compile, not a wrong one). macOS has not been run since docs/71: emulation here does not model it.


## 7. What was tried and dropped, and what it taught

The reason the owner has had new sessions read all eighty documents. Each item: what was done, what happened, the
rule it left. If a plan of yours resembles the left-hand side of one of these, stop and re-read it.

### 7.1 Directions abandoned

1. **Optimizing while lowering.** The built-in optimizing tier decides everything in one pass from bytecode to
   machine IR. Five mechanisms grew to keep values out of the frame - the virtual operand stack (docs/17), the loop
   carry (26-28, 33, 44), float and int locals (48, 58), the inline scratch frame (29-33), the forwarding of frame
   slots in the late expansion - each sound only for
   a region that qualifies *as a whole*, each with its own list of exits that must flush, each a silent miscompile
   whenever an exit was missed, none composing with the others. A typed middle IR was called for in docs/18, 19,
   23 and 37 and postponed each time for one more fast path. **Rule: an optimization is a pass over the graph, or a
   typed instruction with a frame state. Never a new mode of a lowering, never a rule about a whole region.** hir's
   founding property - "an instruction is typed or it is itself" - exists because "a design that needs every
   instruction of a loop or a body to qualify is what got stuck before".
2. **Purity, extended one shape at a time.** Inlined bodies re-run the whole call on a guard failure (docs/40), so
   they must be pure; so `plan_is_pure` learned weakref calls, then method reads in bodies, then cold arms as bets,
   then globals, then joins (docs/50-62, 76). After all of it 50-86% of unspliced plain calls are still refused
   for purity. "Purity is a long tail and I have been walking it one instruction at a time." **Rule: do not add
   purity cases. The fix is frame states with parents and resuming in the callee (6.2).**
3. **"Cheap real frames" for inlined bodies.** Proposed twice (docs/71 section 7, docs/76 section 4) as the way to
   lift purity: build a real frame in line around an impure spliced body. 40-65 instructions to inline a two-line
   setter; and the owner, 2026-11-18: "I thought one of the *major* reasons we were pursuing the whole hir approach
   was to *avoid* 'real frames'?! Are we already right back where we were with baseline, where we just called it a
   dead end yesterday?" **Rule: no frames on the fast path of an inlined call. Ever.**
4. **hir standing on baseline.** hir reached parity with the built-in tier in docs/76 mostly by being handed that
   tier's plans, lowered by that tier's lowering: "same code, so same numbers". The owner: "I said I'm okay with
   reusing common machinery between them, *not* with hir *depending* on baseline ... I had hoped that hir was going
   to wind up outright replacing 'baseline' and allow its eventual deletion, not be yet another layer stacked on
   top of it." **Rule: when hir needs something baseline has, move it to a neutral package and have both use it,
   or build hir's own. A number reached by borrowing is not progress.**
5. **A Python-compiled first tier as a speed tier.** Baseline (docs/05-21) and then rote (docs/66-70) both compile
   everything cheaply. Both lose to a PGO+LTO specializing interpreter on real code - rote by 2-26% - because
   unrolling removes only dispatch (a third of the interpreter's work) and multiplies code size 35-40x in a
   workload whose cost is the front end. They exist because the eval-frame hook taxes uncompiled code 15-17%.
   **Rule: do not tune a compile-everything tier.** Baseline stays as oracle and (for now) profile source, rote as
   a reference for reading the interpreter's caches. Giving baseline inline caches is shelved by the owner.
6. **Isolating the compiler from the program** (docs/75): built in a day in response to one test that patches
   `builtins.len`; removed the same day. See 2.6. The cheap exit - skip the test - was available from the first
   hour. **Rule: before building machinery in response to a failure, price skipping it and ask whether the failing
   program is one paal is for.**
7. **Searching the heap** (docs/63): the compiler used `gc.get_referrers` and walks of all classes, under
   stop-the-world, to find a function for a code object or a class for a recorded pointer. Fine in tests; in a
   process with a large heap, a quarter of warm-up was pauses. **Rule: 2.4.**
8. **The benign-race `vectorcall` store** (docs/73 design): storing a function's entry while other threads call it
   was argued to be harmless. The owner was right that it is not (CPython's own setter stops the world). Batched
   under one stop-the-world instead.
9. **A C build of QBE** as "the other order of magnitude" in compile speed (docs/52): ruled out by the
   only-native-code-is-`_rt` rule. pyqbe was instead made a real Python program (3.6x) under an identical-output
   rule: port faithfully first, then make it idiomatic with goldens unchanged.
10. **Branches.** Exploration branches (`explore/after-rote`, `explore/fall-through`, docs/70) left findings whose
    code the owner had to chase. Master only.
11. **Things measured and found to be nothing** - do not retry without a new reason: code size as the request-time
    bottleneck (docs/56; it costs compile time, not request time); LTO over the runtime's call layers (45,
    slower); zero spill cost for cold blocks (67 and 69, neutral twice); allocating hot blocks before cold ones
    (69: a little better where it ran, 2% more code); helper-effect annotations in the old back end (67, -0.04%);
    a callee-specialized entry in generated code (69, sized, not built); merging the runtime's call functions (72, zero to the instruction); typing `IS_OP` and jumps on True/False
    in hir (76, no change); unbox hoisting on real programs (76, nothing); per-local cold blocks for float
    write-back (48, slower than no deferral); inline reference counts in the first tier (38, compile time blew
    up); a compile budget for cold code (54: 92% of compile time is functions called 1-10 times a request);
    rote's recording as a second profile (70: adds 0.03-0.06x over the interpreter's caches).
12. **Estimates.** They ran high every time they were checked: "ways in through C" delivered 4% against an
    estimate of 5-15% (docs/72); models built from counts had "every count wrong" (docs/70). The projection in 6.2
    (180 instructions to 20) is a projection. Say so when quoting it.

### 7.2 Measuring

1. **The reference interpreter was not a release build** for forty documents (docs/68). Everything "x the
   interpreter" before docs/68 is against a plain `-O3` CPython and is up to 1.55x too kind. Use the PGO+LTO
   build; the bench tools print which one ran; say it with every ratio.
2. **The harness printed the wrong tier from the day it was written** (docs/59) while the log quoted a private script. Only numbers
   an in-repo command reproduces. A disagreement between a tool and a scratch script is the finding.
3. **Each scoreboard was too kind** (2.3). Measure the real programs first; microbenchmarks said "ahead" while
   programs were 1.10-1.81x of the interpreter (docs/74).
4. **Instruction counts are honest and incomplete.** They do not move with load, and they were right when the
   clock (wrong build) was not. But in flat code on Zen 2 they overstate a win: the cost is taken branches,
   indirect calls and code bytes (docs/70) - the optimizing tier ran 0.58x of the instructions for 0.89x of the
   cycles. On the M4 that loss vanishes and what remains is work (docs/71). Both machines are targets; neither is
   in this container.
5. **A null result may be a broken experiment.** Hot/cold layout's first measurement showed nothing because the
   hint never reached the machine code (docs/54); it was the largest single win of that month. Check the emitted
   assembly before believing "no change".
6. **A static census of generated code is not time** (docs/55): generated code was a quarter of the request; two of
   the biggest wins were defects in the runtime found only by profiling the running program.
7. **Before believing a hir number, ask what hir compiled.** hir looked level with the built-in tier while a fifth
   of http_ping had been handed to that tier (docs/78). `x/hirweights.py` and `x/hirstorms.py` first.
8. **Measure every change before committing it**, with all four programs (`x/hirdiff.py`, four minutes). A typed
   `isinstance` that looked obviously right made sql_render 14% slower - the old tier's plan avoided two slow
   paths with helpers the runtime already had. Read the built-in tier's lowering for a site before writing hir's.
9. **Traps that each cost hours**: timing before the compile queue settles (the "optimized" column was first-tier
   code); a clocked-down core (docs/39-40: a correct 0.54x "corrected" to 1.01x); compiled code and storm counts
   outliving an install session or a test (use fresh code objects and fresh processes); the single-stepper's fork
   running the compile threads' queued frees inside the measured request (a phantom 26% regression); a loaded
   machine; layout noise of a few per cent on small programs; a timing wrapper that itself deopted forever; a
   frame sampler blind to compiled frames.

### 7.3 Soundness: the bug classes that recur

1. **Replacing the evaluator means doing all of its job**: frame teardown, the frame chain, `instr_ptr`,
   recursion accounting, the eval breaker at the same points (signals at resumes and after calls). Each was
   skipped once.
2. **"Correct under interpreted callers, fatal under jitted ones"** (docs/32, 34): test compiled callers of
   compiled callees, and deopts under them.
3. **State kept out of the frame is defined by its exits.** Every way out of a region - a leave, a raise, `break`,
   the back-edge check, a call that runs Python, a generator suspension - must put the frame right. hir's frame
   states make this structural; `check` forces every exit.
4. **Anything observable must be current wherever Python can run**: `f_locals` writes, signal handlers, finalizers
   run by a reference dropped, the collector at any allocation. With unboxed or pending state live, either nothing
   that can run Python happens or the frame is put in order first.
5. **Deopt hands state to the interpreter, so mirror it exactly**: tagged `lasti`, thread-local bytecode copies,
   `EXTENDED_ARG`-aware offsets, exception state.
6. **Call-target validity before wider inlining** (docs/73-74): function identity is not code identity
   (`f.__code__ = ...` keeps the function); a replaced `vectorcall` must be honoured; guard the function's version
   against the code's.
7. **Identity and keys**: code objects compare by value (key by identity); never key a cache by `id()` of
   something that can die (twice: feedback on a reusable address, hir's `paired_null`); never dereference a
   recorded pointer; pin what compiled code names.
8. **Fusing two instructions by pattern without checking the consumer** deadlocked the suite (`LOAD_ATTR` +
   `PUSH_NULL` fused before a `CALL_FUNCTION_EX`, docs/52). Check who consumes what you fuse.
9. **A bare `jnz` tests 32 bits** (docs/58): masks and counts over 32 entries, pointers. Test at 31/32 and 63/64.
10. **"A hang is a wrong value until proven otherwise"** (docs/51): the server's poll loop spun because a compiled
    function returned False for a writable socket - a copy-propagation bug in QBE itself, visible only when a
    word-sized temporary was spilled.
11. **Failures that hide**: a compile thread that died silently turned one assembler bug into 27 timeouts
    (docs/30); a silent guard miss meant a whole class of splice had never once run (docs/62); a `NameError` in
    hir's lifter is an engine error, so the function quietly goes to the built-in tier and only a test asking
    *who compiled this* notices. Assert the mechanism ran, not just the answer.
12. **Harden the builder, not the site** (docs/49): a silently replaced block terminator caused a miscompile; the
    builder now refuses it.
13. **Free-threading**: a NULL stack reference is not zero bits; a value read from a shared object is owned before
    use; a visible slot is overwritten before its old value is closed; a returned borrow is strengthened.
14. **Other people's tests find what yours cannot**: the soak's first broad run found a double close present since
    the op was first compiled. And **diff the failing run's own compiler output**: the one crash that reading
    code and regenerating it could not explain was found by recording the IL each failing child had produced and
    diffing it against clean runs' (docs/75).
15. **Tests that share a code object share its compiled code, its profile and its storm counts.** Give a test
    fresh code.

### 7.4 Working

1. **Decisions are the owner's; discuss before cooking.** When results are on the table and the owner is there,
   the next turn is a reading of the numbers and a recommendation - not an experiment already launched. The
   blocks that went wrong (docs/75-76) were long autonomous stretches that drifted from the brief; the corrections
   came as soon as the owner read them.
2. **Stay on the brief's priority.** A nine-hour block gave its first hours to one crash and then a day's
   machinery to its cause. "A ton of time was spent on tracking down the `len` issue ... the response was to build up this
   'isolation' thing, which I don't like the direction of. Honestly I would have been fine with just skipping the
   test."
3. **Validation must not eat the day** ("80+% of a multi-hour work chunk winds up just waiting on 'soak' runs"):
   in the small first, quick soak per change, long runs in the background from a snapshot while work continues,
   full soak at milestones. `DEVELOPING.md`.
4. **Report what was not done and what was not measured**, and call a projection a projection. Every dev-log
   document ends with what was run on which commit.
5. **Say "I was wrong" in the log** when a number or a conclusion is withdrawn, at the place it was made (docs/75
   and 76 carry notes pointing at 77). The log is read later by someone deciding what to trust.


## 8. Looking things up

### 8.1 Words

| word | meaning |
| --- | --- |
| baseline, first tier | the built-in engine's unrolled interpreter, all state in the frame; records feedback |
| opto, the optimizing tier, "the built-in tier" | the built-in engine's second compile, from the recordings |
| rote | the engine that unrolls the specializing interpreter from its own inline caches |
| hir | the typed-SSA engine; the one being built |
| leave, deopt | compiled code handing the frame to the interpreter mid-function (a sentinel return, docs/22) |
| storm | code leaving at one place 64 times; answered by recompiling with that instruction taken as written |
| splice, spliced body | a callee inlined into its caller |
| purity, the purity wall | the rule that a spliced body do nothing observable; what refuses most inlining |
| plan, site plan | what a compile decided for one instruction from the profile (a cache record, a known callee) |
| typed / generic | (hir) an instruction of the graph's own / the bytecode instruction lowered the old way |
| frame put in order | everything the graph held as values written to the real frame, as the interpreter would have it |
| frame state | the interpreter's state at a point, as SSA values; with a parent inside an inlined body (designed) |
| observed mode | (hir) the frame kept current because something took a frame object |
| landing | (hir) continuing past a handler without making the exception it would have caught and not seen |
| call-out | (hir) an instruction's call to something that may run Python or raise, with its own pads |
| watched global | a word per global kept current by a dict watcher; read with one load |
| hookless | a session with no eval-frame hook: entry through each function's `vectorcall` |
| the hook | CPython's PEP 523 eval-frame function pointer; with it set, the interpreter stops pushing frames in line |
| localsplus | the interpreter frame's array of locals and operand stack |
| stack reference, tagged, deferred | `_PyStackRef`: a pointer with tag bits; deferred = no count held |
| MIR / cpy / IL | the machine-level IR / CPython's object protocol as MIR macros / QBE's input language |
| the walls | the interfaces paal -> pyqbe -> pyasm (once text, now records, text kept) |
| the soak | CPython's own test modules run plainly and under the JIT, compared (`paal.tools.soak`) |
| settled | no compiles pending and no more leaving; when steady state is measured |
| real / glue / glue2 / game / numeric | benchmark suites: the owner's programs / microbenchmarks / ten small programs / loops |
| ceval | CPython's eval loop |

### 8.2 Which document for what

| if you need | read |
| --- | --- |
| the design of hir, in full | 73-hir-assessment-and-design (and its -2 reply); the other 73 for the probes |
| hir's current state and the next steps | 78, then 77; 74 for the invariants of the first build |
| why a non-inlined call costs what it does; the callee-made frame | 72, then 71 |
| the asyncio finding | 76 section 5 |
| front-end cost on Zen 2, the hook's tax, hook-free experiments | 70 |
| the PGO+LTO correction and build | 68 (and `DEVELOPING.md`) |
| rote | 66, 69 |
| register allocation and pyqbe's divergence from QBE | 67 (both files), 64, 65 |
| no heap scans, no stop-the-world | 63 |
| what the inliner refuses and why | 62, 71 |
| generators and coroutines, the warm-up curve, the soak's start | 61 |
| watched globals; profiling the running program | 55 |
| code layout, the code arena | 54, 56 |
| the attribute forms of real code; storms and despecialization | 50, 52, 53 |
| escape analysis for records, with the owner's answers | 46 (answers reported in 48) |
| float and int locals (the old tier's) | 48, 58-int-locals |
| exceptions, debuggers, `with`, fidelity | 41 |
| deopt to the interpreter | 22 (then 32, 34 for its two latent bugs) |
| the re-aim at glue | 37 |
| the CPython pin and how a bump is done | 35, 36 |
| recipes, opinfo, the first tier's design | 05, 13 |
| the charter | 00 |
| benchmark output from the owner's machines | `bench_20261114_m4`, `bench_20261114_ws` |

### 8.3 Commands used every day (details: `DEVELOPING.md`)

```
./python -m pytest paal/hir/tests -q -n 40                 # hir's tests
./python -m pytest paal -q -n 44 -p no:cacheprovider       # everything
./python -m pytest paal/tests --engine hir -q -n 44        # the built-in suite under hir (add --hookless)
./python x/hirdiff.py http_ping                            # instructions per request, built-in vs hir (run all four)
./python x/hirweights.py http_ping                         # what a request executes and what hir made of it
./python x/hirstorms.py http_ping                          # where hir's code keeps leaving
./python x/hirgraph.py http_ping <qualname>                # one real function's graph
./python x/hirbench.py real                                # time, four programs, four engines (quiet machine only)
./python -m paal.tools.soak --engine hir [--full]          # CPython's tests under the JIT
make check                                                 # flake8, ruff, mypy: gate every commit on all three
```

*Maintaining this document*: it is a compaction as of docs/78. Do not edit history into it piecemeal. When the
dev log has grown enough that reading "this plus everything after 78" is again too much, write its successor from
this document plus the newer ones, and say in both which is current.
