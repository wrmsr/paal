# Development Log

## 2026-07-09

Checkpoint: exceptions out of jitted code now produce **correct tracebacks**, `f_lineno`/`sys._getframe()` are correct
inside jitted frames, and - uncovered along the way - the frame chain is now sound, which closes a latent GC hole.

The starting question was "can we fabricate frames for proper exception support?" The answer is that we don't need to:
because eager-localsplus keeps *all* frame state in the real `_PyInterpreterFrame`, the frame is always materialized -
we were just failing to *maintain* it. Three things were missing.

### A — instr_ptr sync

`f_lineno`, `f_lasti`, and every traceback line derive from `instr_ptr - bytecode_base`. We never wrote `instr_ptr`, so
it held stale bytes from whatever last used that data-stack slot (a 4-line function reported line 23, `f_lasti=194`). The
generated code now calls `paal_set_instr_ptr(frame, offset)` at every may-error point (each may_error leaf, CALL,
FOR_ITER) - `frame->instr_ptr = _PyFrame_GetBytecode(frame) + offset/2`, using the frame's own thread-local bytecode
copy. It rides alongside the `sync_sp` already emitted there, so the two together form the safepoint: correct stack for
the GC, correct instruction for the unwinder.

### B — traceback entry on unwind

The default evaluator records a frame in the traceback as an exception unwinds through it; we cleared and popped the
frame and returned NULL without doing so, so jitted frames silently vanished from tracebacks (the exception object was
right, but the frame was gone). `paal_eval_frame` now, on the NULL path, materializes the frame object
(`PyThreadState_GetFrame`, an exported entry point - `_PyFrame_GetFrameObject` inlines an unexported symbol) and calls
`PyTraceBack_Here` before teardown. With instr_ptr correct, the line is right.

### The real bug: the frame chain was never linked

Testing nested tracebacks (a jitted frame raising through *another* jitted frame) exposed something more fundamental:
only the deepest jitted frame appeared. `_PyEvalFramePushAndInit` does **not** set `frame->previous` - linking the frame
into the thread's chain is the *eval function's* job, which the default evaluator does at entry and we had skipped
entirely. So every jitted frame's `previous` was garbage, and `tstate->current_frame` was never made to point at the
running frame. That silently broke:

- **nested tracebacks** - each frame's unwind couldn't find its caller;
- **`sys._getframe()` / `f_back` walks** through jitted frames;
- **`tstate->current_frame` restoration** after a jitted call (the caller resumed with a corrupt current frame);
- most seriously, **the cycle GC**, which walks live frames via `tstate->current_frame` and `previous` - a jitted
  frame not in that chain would not have its operand-stack refs traced, so a GC at an allocation point during jitted
  execution could free live objects. The leak tests never happened to trip it; it was a real hazard.

The fix mirrors the default evaluator's frame lifecycle exactly: at entry, `frame->previous = tstate->current_frame;
tstate->current_frame = frame;` and on exit restore `tstate->current_frame = frame->previous` before the teardown. Now
sub-calls from jitted code link back correctly, introspection walks the true stack, and the GC traces jitted frames.
Verified: nested `outer -> middle -> inner` tracebacks byte-match the interpreter; deep recursion tracebacks reach full
depth; `sys._getframe().f_lineno` and `f_back` chains are correct across jitted frames; and `fib(20)` / a
list-allocating loop stay correct under `gc.set_threshold(1)` (collect on nearly every allocation).

### Still refused

Exception *handlers* (try/except inside jitted code) remain refused - that is the exception-table CFG + handler-lowering
work, which now has its prerequisite (a correct, current frame with a live instr_ptr) in place. This slice was about
being honest when an exception leaves jitted code; handling one inside is next when the op set is broad enough that
try/except bodies actually compile.

### State

`make check` (flake8 / ruff ALL / mypy) green; the paal suite is 82 tests on amd64 Linux 3.14.6t. No new ops (26); this
was all `_rt` + lowering. The tier now runs recursive, call/loop/method-heavy Python that is also correctly debuggable -
tracebacks, line numbers, and frame introspection all match the interpreter.
