# Development Log

## 2026-07-09

Checkpoint: the baseline tier compiles calls, globals, and attribute reads - the frontier that turns it from "arithmetic
and control flow" into something that runs ordinary application Python. New ops: `LOAD_GLOBAL`, `LOAD_ATTR` (classic
form), `PUSH_NULL`, `POP_TOP`, and `CALL` (positional).

### Oparg-shaped stack effects

These opcodes broke an assumption the tier had leaned on: that every operand-stack slot is exactly one value. CALL pops
`2 + oparg` (callable, self_or_null, and an `args[oparg]` array); the call-form `LOAD_GLOBAL`/`LOAD_ATTR` conditionally
push a `null`/`self_or_null` sized `oparg & 1`. So a slot now carries a `size` expression (`StackSlot(name, size)` in the
table; a bare name stays the single-slot case), and the front-end computes each instruction's pops/pushes by evaluating
those sizes against the concrete oparg. The worklist stack-depth analysis is otherwise unchanged - depths stay statically
known, so eager-localsplus still needs no phis.

A general refusal fell out of this for free: if a recipe doesn't produce a conditional output slot, codegen records its
size expression in `refuse_when_present`, and the front-end refuses any instruction whose oparg makes that slot appear.
That is exactly how the method-load form of `LOAD_ATTR` (`obj.meth()`, which pushes a second `self_or_null` and needs the
stackref method helper) is rejected today - fail closed, automatically, with no special-case code.

### Globals and attributes

`LOAD_GLOBAL` spans two uops (`_LOAD_GLOBAL` + `_PUSH_NULL_CONDITIONAL`), so a recipe may now name append-only
`also_uops` whose pushes join the stack shape. It lowers to `paal_load_global` (the globals->builtins lookup via
`_PyEval_LoadGlobalStackRef`, handed back as an owned `PyObject*` or NULL) plus a `Null` intrinsic for the conditional
marker. Classic `LOAD_ATTR` is `paal_getattr` (`PyObject_GetAttr`), shaped exactly like `BINARY_OP` (borrow, leaf,
steal, close). `PUSH_NULL` is the `Null` intrinsic; `POP_TOP` is a `Close`. Verified natively: global reads, plain and
chained attribute reads, and `NameError`/`AttributeError` propagation, all leak-free.

### CALL

The intricate one, and it fits the eager-localsplus model beautifully: the operand stack **is** a contiguous
`_PyStackRef` array, which is exactly what a vectorcall wants. `paal_call` takes a pointer to the callable's stack slot
and the oparg, treats a non-null `self_or_null` as a bound-method receiver (argument 0), converts the stackref window to
a `PyObject*` array with the interpreter's own `_PyObjectArray_FromStackRefArray`, and `PyObject_Vectorcall`s it. We do
not inline Python callees (always a general call - simpler, and correct).

Because CALL is variable-arity in both its inputs and its cleanup, it gets a bespoke lowering path (marked by a `DoCall`
intrinsic) rather than the fixed-slot recipe walk. The ownership contract mirrors binary ops: `paal_call` does **not**
close its inputs; on the success path the generated code steals the result and closes callable + self_or_null + each of
the `oparg` args (a compile-time-unrolled loop, since oparg is known), then pushes the result over the callable's slot;
on error it leaves the inputs live at full stack depth for frame teardown to close - no double-close. The args are synced
onto the operand stack (GC-visible) before the call, per PEP 703.

Verified natively on amd64: builtin calls (`len(x)`), calls through a local (`f(a, b)`), nested calls
(`len(str(x))`), statement calls with side effects (`f(); ...` + POP_TOP), 5-argument calls (crossing the fast-call
small-stack boundary), callee exceptions and non-callable `TypeError` propagating, and **recursion through the JIT**
(`fib(15) == 610`, where the recursive callee is the same now-native code object - exercising nested JIT frames and the
frame-teardown path from doc 07). Refcount stress: 500-1000 iterations each freeing a fresh argument object and a fresh
capturing callable, all finalized (real `__del__` counts, not `getrefcount`).

### Not yet

Method calls (`obj.meth(...)`) need the method-load `LOAD_ATTR` (its second `self_or_null` output and
`_Py_LoadAttr_StackRefSteal`); they are cleanly refused for now. `CALL_KW`/`CALL_FUNCTION_EX` (kwargs, `*args`) and the
iterator protocol (`GET_ITER`/`FOR_ITER`, i.e. `for` loops) are the other big gaps. CALL also defers its own
`_CHECK_PERIODIC` - loop backedges already carry the interrupt check (doc 07), so call-in-loop stays interruptible.

### State

`make check` (flake8 / ruff ALL / mypy) green; the paal suite is 72 tests, all passing on amd64 Linux 3.14.6t. The
generated `_op_infos.py` holds 22 ops.
