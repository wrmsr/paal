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


## Conformance batch: JUMP_BACKWARD_NO_INTERRUPT + the container spreads

Alongside the feedback work (independent axis), a coverage batch on the conformance track:

- **`JUMP_BACKWARD_NO_INTERRUPT`** — the deliberately *non*-interrupting backedge (async-generator finalization, some
  comprehensions). It shares `_JUMP_BACKWARD_NO_INTERRUPT`'s semantic uop with `JUMP_BACKWARD` but folds in **no**
  `paal_check_periodic`: a bare `control='jump'`, empty body. One-line override.
- **The container spreads** — `LIST_EXTEND` (`[*a]`), `SET_UPDATE` (`{*a}`), `DICT_UPDATE` (`{**a}`), and `DICT_MERGE`
  (the `**kwargs` merge). All four share `LIST_APPEND`'s shape: an oparg-deep target container (peeked) + the top
  iterable/mapping (consumed). The generic lowering walk already addresses named single-slot inputs across an
  `unused[oparg-1]` window at their correct oparg-deep offsets, so each is just an override recipe + a shim. Each shim
  (`paal_list_extend`/`paal_set_update`/`paal_dict_update`/`paal_dict_merge`) **folds in ceval's exact error-message
  rewrite** — `[*5]` raises the identical "Value after * must be an iterable, not int", a `**non_mapping` the identical
  "object is not a mapping", a duplicate `**kwargs` key the identical "got multiple values for keyword argument" —
  because conformance means identical tracebacks, not just identical happy-path values. (`DICT_MERGE` is correct by
  construction but only *reachable* alongside `CALL_FUNCTION_EX`, which they co-occur with at kwargs call sites; it
  lights up once that lands.)

**`CALL_FUNCTION_EX`** — `f(*args, **kwargs)`. A fixed four-slot window `[func, null, callargs, kwargs]` (kwargs is a
PUSH_NULL when the call has no `**`, not oparg-conditional — so the arity is fixed, and `_DO_CALL_FUNCTION_EX` already
gives the `4 in -- 1 out` net). A new `CallFunctionEx` self-lowering marker + a bespoke lowering path modelled on
`_lower_call` (read the window in place, steal the result, close func/null/callargs/kwargs on success, leave live for
teardown on error). The `paal_call_function_ex` shim folds in `_MAKE_CALLARGS_A_TUPLE` (coerce a non-tuple callargs — a
generator, say — with ceval's exact "argument after * must be an iterable" rewrite) then `PyObject_Call`. This is also
what finally **exercises `DICT_MERGE`**, which builds the `**kwargs` dict immediately before the call.

**`IMPORT_NAME` / `IMPORT_FROM`** — `import x` and `from x import y`. Both are plain leaf calls into ceval's own
`_PyEval_ImportName` / `_PyEval_ImportFrom` (the name comes from `co_names[oparg]`, via the same `_PyFrame_GetCode`
lookup `paal_frame_name` uses), so they are shim + `LeafCall`-recipe ops in the established mould — `IMPORT_NAME`
consumes its `level` + `fromlist`, `IMPORT_FROM` peeks the module and pushes the pulled attribute. Adding them unblocked
36 code objects at once (the two always co-occur in `from`-imports). Their error paths raise the identical `ImportError`
("cannot import name … from …").

Adding these surfaced a nice second-order effect: **four tests that used `import os` as their canonical "unsupported op"
example started failing** — because `IMPORT_NAME` is now *supported*. They were retargeted to ops that are
**permanently** out of scope: a generator's `RETURN_GENERATOR` (for the pure decode/compile-refusal checks) and, where
the code must actually *execute* to be counted hot, a nested `class` (`LOAD_BUILD_CLASS`). A refusal test should pin to
something the tier will never model, not to the next thing on the coverage roadmap.

**`LOAD_SUPER_ATTR`** — `super().attr` / `super().method()`. Structurally a twin of `LOAD_GLOBAL`: a core leaf
(`_LOAD_SUPER_ATTR`, 3 in → 1 `attr`) plus `also_uops=('_PUSH_NULL_CONDITIONAL',)` for the LOAD_METHOD (`oparg & 1`)
form's conditional NULL (the attr is an already-bound method, so a plain NULL marker beside it suffices — no
specialization). The `paal_load_super_attr` shim builds the super object and reads `co_names[oparg >> 2]`. The subtle
part is **zero-arg `super()`**: the `super` builtin, called with nargs 0, introspects `tstate->current_frame` to find
`self` (localsplus[0]) and the `__class__` freevar cell. Under the JIT that current frame *is* our eager-localsplus
frame, holding exactly those, so zero-arg super resolves identically to the interpreter — verified for the method, attr,
explicit-two-arg, and method-with-args forms.

**80 ops. 62.3% → 65.6%** of our own corpus compiles.

### A cold-start compile-storm the coverage surfaced

Adding ops broke *two* interruptibility tests — and the cause is instructive. Under `install(threshold=1)` (a test
convenience), the JIT compiles **every** function called once, including all of `threading`'s internals that run during
paal's own `install()`/thread-startup. Those flood the FIFO compile queue *ahead* of the test's target function. The
pure-Python pyqbe+pyasm backend runs ~7 ms/instruction (in-process; the self-hosting target), so a 123-instruction
`Condition.wait` takes ~0.9 s — and previously those functions **refused early** on an unsupported op and cost nothing.
More coverage means more of them *fully* compile, so the startup storm crossed the test's 5 s wait for its own function
to go READY.

The fix is to make the tests realistic rather than to paper over a timeout: `install(threshold=50)` and warm the target
in a loop, so only the genuinely-*hot* function crosses the threshold while once-called startup functions never queue.
The storm vanishes; the tests compile their target in <1 s and pass in ~1.7 s (down from timing out). Worth noting for
the record: cold-start latency to JIT the *first* user function under a low threshold is real (the queue + a slow
pure-Python backend) — a future concern for the backend-speed / don't-JIT-our-own-plumbing work, not a correctness bug.


## Where it landed

148 tests green; `make check` clean. The leak is gone and regression-tested.

Coverage of our own corpus is **62.3% → 65.6%** (80 ops). The remaining blockers, by census:

- **`LOAD_FROM_DICT_OR_GLOBALS` (848 sole, ~22% of the corpus)** — still the single biggest lever by far, and still
  low hot-value (PEP-649 `__annotate__` scopes run only when `__annotations__` is read). This one op alone would take
  coverage past ~84%. Task #34.
- **class-body / module scopes** — `LOAD_NAME` / `STORE_NAME` / `LOAD_LOCALS` (333/333/278 usage, 0 sole: they
  co-occur, so they land as a set). `f_locals`-based, also not hot. Task #34.
- **generators / coroutines** — `RETURN_GENERATOR` / `YIELD_VALUE` / `SEND` / `GET_YIELD_FROM_ITER` / `CLEANUP_THROW` /
  `END_SEND` (~135). **Deliberately out of scope**: suspendable frames are a different execution model, not this tier's
  job. (These are now the canonical "permanently unsupported" ops the refusal tests pin to.)
- **`with` cleanup** — `LOAD_SPECIAL` / `WITH_EXCEPT_START` (17 each) for the exceptional exit path of `with`.
- small tail: `BUILD_SLICE` (extended-slice form), `MATCH_*`. The baseline can now be configured to
either execute 1:1 (default) **or** profile itself — the first concrete step toward feeding an optimizing tier, and a
template for the next instrumentation we hang off this substrate (call-site feedback, branch bias, value profiling).

Design notes for whoever picks this up:

- **~~Feedback is left-operand only, `BINARY_OP` only~~ — done.** Feedback now records **every size-1 input operand**
  of an instrumented op (one buffer word each, in stack order), across `BINARY_OP`, the unary ops, `TO_BOOL`, `IS_OP`,
  and `CONTAINS_OP`. The readout is a `SiteFeedback` per site with a per-operand `TypeFeedback` tuple (`.left`/`.right`
  convenience for the binary shape); a `BINARY_OP` site now yields `(lhs_type, rhs_type)`, exactly what a guarded
  specialization needs, and the two operands poison to polymorphic independently. `codegen._plan_feedback` lays out the
  words (contiguous run per site); `lowering._emit_feedback` walks the op's inputs and emits one state-machine update
  per operand. Growing the op set is still just `INSTRUMENTED_OPS` in `feedback.py` — the bespoke ops
  (`CALL`/`FOR_ITER`/`COMPARE_OP`) would each need their own operand-locating logic since they don't take the generic
  input-walk path.
- **The buffer never counts iterations**, only type identity. A hotness/execution counter per site is a trivial
  add (another word, an unconditional `inc`) when the optimizer wants a confidence threshold.
- Still ahead on the **conformance** track (the stated primary goal — handle *all* bytecodes, identical tracebacks):
  the task #33 hot follow-ups (container spreads, `CALL_FUNCTION_EX`, `with`, `super()`, imports) and task #34
  class-body/annotation scopes. Feedback and conformance are independent axes; this entry advanced the former.
- The longer arc (per the standing directive): once conformance is solid, an **optional mode that decouples from
  localsplus** — storing some operand-stack values in registers — as the first step toward full CFG virtualization.
  The baseline must always remain configurable back to dumb-1:1; feedback already models exactly that (a mode flag,
  default off, additive instrumentation).
