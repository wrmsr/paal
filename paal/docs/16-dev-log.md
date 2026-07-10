# 16 — dev log: co_extra migration, the leak, and type feedback

This entry covers two linked steps: (1) moving per-code JIT state off a hand-rolled registry and onto CPython's
`co_extra` slot — which fixed a real memory leak — and (2) the first piece of the *profiling substrate*: per-`BINARY_OP`
type feedback. The framing throughout: the baseline tier exists to be a **malleable but correct** executor we can weave
instrumentation into, en route to an optimizing tier. Not for speed.


## co_extra: per-code state that lives and dies with the code

Before this, the runtime kept a `PaalCodeState` for each code object in a module-owned, linearly-scanned
`code_states[]` array, and it did `Py_INCREF(code)` to key by it. Two problems:

- **O(n) lookup** on the eval-frame hot path (scan the array every call).
- **A leak.** The `Py_INCREF(code)` pinned *every code object we ever counted* alive forever — the array was never
  reaped. Any short-lived compiled function (the common case: `exec`'d snippets, closures, comprehensions) never died.

The fix is the PEP 523 companion mechanism: `PyUnstable_Eval_RequestCodeExtraIndex(freefunc)` reserves a hidden
`void*` slot on every code object; `PyUnstable_Code_Get/SetExtra` read and write it. We hang the `PaalCodeState` off
that slot. `code` becomes **borrowed** (no incref — the state lives *on* the code, so it can't outlive it), and the
registered **freefunc reaps the state when the code object is collected**. Lookup is O(1). No array, no traversal, no
`clear`-time release. Invisible to Python-level analyzers — which was the whole reason we didn't just stuff more into
`co_consts`.

Install/uninstall sessions are handled by a `generation` counter on both the runtime and each state. A state from a
prior session is reused as-is if it's `READY`/`FAILED` (those results are session-independent — this is what stops a
recompile storm on re-install), and reset to `COUNTING` only if it was a stale `QUEUED` (its request died with the old
queue).

### The *second* leak

`co_extra` fixed the C side, but a leak test (500 distinct compiled-then-dropped functions) still showed +1000 live
code objects. Root cause was Python-side: `JitRuntime` kept `self._failures` and `self._compiled_metadata` as plain
dicts **keyed by the code object** — strong references pinning every compiled/failed code forever, mirroring the exact
bug we'd just removed from C. Fix: both are now `weakref.WeakKeyDictionary`. The C-side `co_extra` state is the
authoritative per-code store; these weak maps just hold the richer Python objects (the `CompileFailure`, the metadata
dict) and drop them when the code dies.

With both fixed, the leak test goes from **+1000 → delta 0** for 500 distinct compiles. `test_lifecycle.py` locks this
in (a compile-many-drop-many loop asserting the live code-object count stays flat, plus a reinstall-reuse test).


## Type feedback: the baseline starts to *observe*

This is the first thing the baseline does beyond executing 1:1 — and the reason the whole malleable-executor framing
exists. Under `install(feedback=True)` (off by default; the baseline stays dumb-1:1 unless asked), each `BINARY_OP`
site is instrumented to record the **left operand's type** into a per-code feedback buffer on every execution. The
optimizing tier will read these back to specialize (`int + int` → a direct long add + a type guard).

**The buffer** (`paal/feedback.py`) is a plain `bytearray`, one 64-bit word per site. Its data address is baked into
the machine code as an immediate — same "generated code touches memory by address" discipline as everywhere else. It
rides in the compiled code's `metadata` dict, so **`co_extra` pins it for exactly the code's lifetime**: buffer and
native code (which writes to the buffer's address) are allocated and reaped together. No global registry, nothing to
free by hand — the leak-free lifetime we just built for free.

**Slot encoding** — a monomorphic/polymorphic state machine the generated code advances with two pointer compares and
a store:

```
0                     UNOBSERVED   — site hasn't run
1  (POLYMORPHIC)      ≥2 distinct types seen — not worth specializing
else (a type pointer) MONOMORPHIC  — every run so far saw this one type
```

A type pointer is never 0 or 1, so the states never collide. The stored pointer is **borrowed** — no refcount touched
on the hot path. It's valid while an observed object of that type is alive; builtin types (int/float/str/…) are
immortal, so the common case always resolves. A since-freed user type reads back as `None` (state still
`'monomorphic'`, just no resolvable `type`).

**The codegen** (`_emit_feedback` in `lowering.py`) is deliberately unable to affect correctness: it borrows the input
stackref (untag — no refcount, no Python), reads its type via a new one-line `paal_type` shim (`Py_TYPE`, borrowed),
and writes **only to the private feedback buffer** — never to localsplus. So even a bug here is "wrong feedback," never
"wrong result." Because borrow and `Py_TYPE` run no Python and can't trigger GC, the update needs **no safepoint**
(`sync_sp`/`instr_ptr`) — it slots in before the op's recipe with three tiny basic blocks.

**Readout**: `get_type_feedback(fn)` → `{bytecode_offset: TypeFeedback(state, type)}`, resolved from the buffer in pure
Python. `None` if the code isn't compiled, or was compiled without feedback.

`test_feedback.py` covers: off-by-default (no buffer, `get_type_feedback` is `None`), monomorphic-int detection at two
sites, poisoning to polymorphic on a second operand type (and staying poisoned when it reverts to int), site offsets
matching `dis`'s `BINARY_OP` offsets exactly, and — at every step — that the instrumented function returns the same
result as plain Python.


## Where it landed

134 tests green; `make check` clean. The leak is gone and regression-tested. The baseline can now be configured to
either execute 1:1 (default) **or** profile itself — the first concrete step toward feeding an optimizing tier, and a
template for the next instrumentation we hang off this substrate (call-site feedback, branch bias, value profiling).

Design notes for whoever picks this up:

- **Feedback is left-operand only, `BINARY_OP` only** — v1 scope. `BINARY_OP` feedback for the optimizer really wants
  the *pair* `(lhs_type, rhs_type)`; the slot is one word today. Widening to a pair (two words, or a small interned
  pair-id) is the obvious next increment. `INSTRUMENTED_OPS` in `feedback.py` is the one place to grow the op set
  (COMPARE_OP, CALL, FOR_ITER…).
- **The buffer never counts iterations**, only type identity. A hotness/execution counter per site is a trivial
  add (another word, an unconditional `inc`) when the optimizer wants a confidence threshold.
- Still ahead on the **conformance** track (the stated primary goal — handle *all* bytecodes, identical tracebacks):
  the task #33 hot follow-ups (container spreads, `CALL_FUNCTION_EX`, `with`, `super()`, imports) and task #34
  class-body/annotation scopes. Feedback and conformance are independent axes; this entry advanced the former.
- The longer arc (per the standing directive): once conformance is solid, an **optional mode that decouples from
  localsplus** — storing some operand-stack values in registers — as the first step toward full CFG virtualization.
  The baseline must always remain configurable back to dumb-1:1; feedback already models exactly that (a mode flag,
  default off, additive instrumentation).
