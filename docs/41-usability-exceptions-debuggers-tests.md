# 41 — usability: exceptions, debuggers, `with`; the qbe commits; a faster test suite

This stretch was about what has to work for paal to be usable at all: deopt, frame materialization, `locals()`, pdb,
and above all exceptions. It also covers two upstream qbe commits and the test-suite tooling. Two latent crashes and
one test-order bug turned up along the way. Glue-suite performance is unchanged from doc 40.


## Where each requirement stands

| requirement | status | tested by |
|---|---|---|
| exceptions | works, incl. tracebacks, chaining, `finally`, `with` | `test_exceptions.py` (differential, both tiers) |
| deopt | works; deopts inside an exception handler fixed | `test_deopt.py`, `test_exceptions.py::…deopt_inside_a_handler…` |
| frame materialization | jitted frames are real, current frames | `test_introspection.py` (differential, both tiers) |
| `locals()` | works | `test_introspection.py` |
| pdb / tracing / profiling | works (falls back to the interpreter) | `test_debugging.py` (real pdb session) |

Gaps that remain are named under each section below.


## Exceptions

**Where traceback entries get added.** ceval adds a frame's traceback entry at its `error:` label: when an exception
is raised in, or propagates into, the frame, before the handler search. Re-raises (`RERAISE`, a bare `raise`) skip
it. paal instead added the entry only as an exception *left* a jitted frame, so a jitted frame that **caught** an
exception was missing from `e.__traceback__`.

Now every error destination comes in two variants, one that records the traceback entry and one that doesn't:

- the frame exit: `error` / `error_raw`;
- the landing pads (`_PadKey.traceback`);
- the carried-region pads.

`RERAISE` and a bare `raise` take the raw variant, and the hook no longer adds an entry on exit. The new helper is
`paal_traceback_here`.

**`lasti` is CPython's tagged int now. This was a latent crash.** A landing pad pushed `lasti` as a heap `PyLong`
byte offset, and paal's own `RERAISE` decoded that. ceval's unwinder pushes `PyStackRef_TagInt(code-unit index)`, and
its `RERAISE` untags it. So a frame that deopted inside a handler handed ceval a `PyLong` where it expected a tagged
int, and ceval took a garbage `instr_ptr` from it.

- Pads now push the tagged int. It's a compile-time constant, so there is no allocation and no unchecked allocation
  failure.
- `RERAISE 1`/`2` untag it inline (MIR gains `sar`).
- The encoding comes from the layout (`stackref_int_tag`, `stackref_int_scale`).
- The regression test is a `with` whose `__exit__` brings a debugger in, so the frame deopts between the pad and
  ceval's `RERAISE 2`. It segfaults with the old encoding.

**`with` statements compile.** That needed `LOAD_SPECIAL` and `WITH_EXCEPT_START`: hand recipes pinned to their DSL
fingerprints (the guard from doc 36 caught both as unpinned, as designed), bespoke lowerings, and transcribed helpers
(`paal_load_special`, `paal_with_except_start`). It also needed `RERAISE 2`. `with` is common in glue code, and in
`threading`'s internals.

**`test_exceptions.py`** runs a corpus in the interpreter, then compiled at both tiers. It compares the exception
type and args, every traceback frame with its line number, and the `__cause__`/`__context__` chain. The corpus:

- uncaught through several frames;
- caught in the frame;
- bare re-raise, `raise e`, `raise ... from`, `raise ... from None`;
- implicit context;
- `finally`;
- nested handlers;
- handlers inside loops;
- errors from arithmetic and from getattr;
- `else` clauses;
- seven `with` shapes: normal exit, propagate, suppress, nested with `return`, failing `__enter__`, failing
  `__exit__`, and an object that isn't a context manager.

There is also a negative control: with traceback recording disabled, the corpus fails.

**Gaps:** `except*` (`CHECK_EG_MATCH`) and generators don't compile yet. Their functions run in the interpreter,
which is correct but uncovered.


## Debuggers, profilers, tracers (pdb works)

Native code emits no monitoring events: no LINE, CALL, RAISE and so on. Two mechanisms close that gap.

- **At entry.** The eval-frame hook runs a frame in the interpreter while any monitoring that wants its events is
  active:
  - `sys.settrace` / `setprofile`, which since 3.12 are built on `sys.monitoring`;
  - a tool's global events (`interp->monitors`);
  - local events on that code object.

  It still counts and queues calls. Code marked `@compile_under_instrumentation` opted in to running jitted under a
  debugger (for single-stepping the JIT's own tests); that mark is now recorded in the code state at attach
  (`run_under_monitoring`).
- **Mid-frame.** A debugger arrives in a running frame through a call: `breakpoint()`, `pdb.set_trace()`,
  `sys.settrace()`, or `__exit__`. After every such call (`CALL`, `CALL_KW`, `CALL_FUNCTION_EX`, `WITH_EXCEPT_START`),
  jitted code compares the instrumentation version (the eval breaker's upper bits) with the one captured at entry. If
  it moved, the frame deopts to the interpreter at the next instruction. CPython has already instrumented the bytecode
  of every executing frame, so the debugger sees the rest of its lines.

**`test_debugging.py`** compares each of these with the interpreter, with negative controls for both mechanisms:

- `settrace` on a jitted function;
- tracing turned on inside a running jitted frame;
- a **real pdb session** (`p`, `next`, `continue`) through a jitted function;
- `sys.monitoring` local events.

- **On back-edges.** A loop with no calls never reaches a post-call check, so a debugger or tool attached from
  *another* thread needs one more check. The back-edge's periodic check already reads the eval breaker, so it also
  takes its slow path when the version moved. The slow path is also taken every 64 iterations anyway, which matters
  because `sys.monitoring.set_local_events` moves no global version: it only re-instruments that code's bytecode in
  place. There, `paal_check_periodic` asks whether monitoring now wants this frame's events (global or local, minus
  the opt-in mark) and returns a deopt request; the frame continues in the interpreter at the `JUMP_BACKWARD`, with
  carried locals flushed first. A test attaches `sys.monitoring` LINE events from the main thread to a call-free
  jitted loop running on a worker, which must start reporting lines; negative control run.

  (`threading.settrace_all_threads` doesn't reach a frame that is already running, *in the interpreter either*: a
  global trace function only sees new frames' `call` events unless the running frame's `f_trace` is set. paal matches
  that.)


## Frame materialization and `locals()`

A jitted frame is a real `_PyInterpreterFrame`. The generated code keeps its localsplus, stackpointer and `instr_ptr`
current at every point where Python can run. `test_introspection.py` checks this at both tiers against the
interpreter:

- the frame's own frame object, and `f_back`;
- a callee reading its jitted caller's `f_locals` and line number;
- `locals()`;
- `traceback.extract_stack` and `inspect.currentframe`;
- a PEP 667 write through `f_locals`;
- peeks from inside a loop.

**Gaps, both by design for now:**

- **Loop-carried locals** sit stale in localsplus while their loop runs (docs 26 and 33). Only an adversarial GC
  finalizer can observe that, because a carried region contains no calls.
- **An inlined callee has no frame of its own.** Its pure body can't call Python, so that isn't observable either. A
  deopt inside it re-runs the whole call in the interpreter.

Inlining bodies that *can* call Python needs **multi-frame deopt**: building the callee's frame from saved state and
handing both frames to the interpreter. That remains the main structural piece for general inlining (doc 37).


## The two qbe commits

- **`80d745c`** (arm64: extern with offset). arm64 instruction selection now materializes an extern's address in a
  register and adds any offset *after* the GOT load, and emit asserts that a GOT access carries no offset. The apple
  thread-local path shares that structure.
- **`e786f06`** (rv64: pc-relative globals). rv64 loads a global with `lla` and an extern with `lga` (via the GOT),
  instead of `lui`/`addi` absolute addressing, so PIE links work. An extern with an offset is refused, as upstream.
- **`fa19d3c`**, which sits between them upstream, is a C strict-aliasing fix. pyqbe needs nothing for it: it
  already reinterprets the double's bits correctly.

`ref/qbe` moves to `e786f06`. pyqbe's differential suite passes against it.


## The test suite

- **Skip switches.** A repo-root `conftest.py`, not packaged, adds `--skip-backends`, `--skip-pyqbe` and
  `--skip-pyasm`, plus the environment equivalents `PAAL_TEST_SKIP_BACKENDS`, `PAAL_TEST_SKIP_PYQBE` and
  `PAAL_TEST_SKIP_PYASM` set to 1. They affect test collection only, never the JIT.
- **pytest-xdist** was already a dev requirement; now the suite uses it. `make test-fast` (`-n auto`, without the
  pyqbe/pyasm suites) takes about 1 min. `make test-par` (everything) takes about 2 min, against about 16 min
  sequentially. The xdist workers share one build of the reference qbe.
- **A bug that test order had hidden.** The `co_extra` slot index was reserved only by `install()`. So
  `enqueue_compile_request`, `disable_code` or `attach_code` before any install handed CPython −1, a `SystemError`.
  The sequential order always installed first. It's now reserved wherever a code state is created.
- **Readiness deadlines** in the tests went from 10–12 s to 60 s. With `threshold=1`, a fresh process now compiles
  `threading`'s `with`-using internals first, which takes about 7 s. The helpers return as soon as the state settles,
  so the longer deadline costs nothing.


## Next

- **Performance, picking up from doc 40:** `LOAD_GLOBAL` caching, bimorphic call sites, inlining calls with
  arguments.
- **The radar gaps above:** the back-edge debugger check, `except*`, generators, multi-frame deopt.

`make check` clean. Full tree, parallel (`make test-par`): 2282 passed, 130 skipped, 8 xfailed. JIT suite
(`make test-fast`): 457 passed.
