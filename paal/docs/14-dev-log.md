# Development Log

## 2026-07-10

### Exception handling, Phase A: exception edges + comprehensions run natively

The front-end refused any code carrying a `co_exceptiontable`. That wall is gone: the baseline now lowers the zero-cost
exception table into control flow, and **inlined comprehensions compile and run natively - including when they raise
mid-iteration**. This is the long-planned groundwork, and it drops out of the eager-localsplus model almost exactly as
the `exceptiontable.py` docstring predicted: because every may-error leaf already exits by leaving CPython's exception
set, "catching" is just routing that error edge to the handler with the operand stack unwound to the table depth.

**Front-end (`frontend.py`).** `decode` parses the table (was: refuse) and gives each instruction a `HandlerInfo`
(target, level, lasti) for the innermost protected range containing it - ranges are non-overlapping, so the first
match wins. Handler targets become block leaders; each handler block is seeded as a worklist root at entry depth
`level + lasti + 1` (the table depth plus the pushed exception, plus the faulting offset when `lasti`). The stack-depth
consistency check the CFG already runs now also guards handler seeds.

**Lowering (`lowering.py`).** The single `error` label (return NULL → frame teardown) becomes per-site routing.
`_error_dest(instr, fault_depth)` returns the frame exit when the instruction is unprotected, else a **landing pad** it
records for emission after all blocks (a pad can't be woven into the block that jumps to it). A pad:

1. takes the raised exception first (`PyErr_GetRaisedException`, owned) - before any close, so a finalizer can't lose it;
2. unwinds the operand stack from the fault depth to the handler level, XCLOSE-ing each slot;
3. pushes the faulting offset (`PyLong_FromLong`) when `lasti`, then the exception (`paal_sr_steal`);
4. syncs the stack pointer to the handler entry depth and jumps to the handler block.

Every may-error site (`LeafCall`/`LeafCallTable`/`LeafCallInt`, `_lower_call`/`_lower_build`/`_lower_compare`, and
`FOR_ITER`'s real-error edge) now targets `_error_dest` at its own synced depth - so on error inside a protected range,
control lands in the handler with exactly the live stackrefs CPython would have. Pads are keyed by
`(handler, level, lasti, fault_depth, offset)` so identical sites share one. All the exception-object calls
(`PyErr_GetRaisedException`/`SetRaisedException`, `PyLong_FromLong`) are exported CPython symbols dispatched directly via
`paal.symbols` - no new C.

**New opcodes.** `LOAD_FAST_AND_CLEAR` (the comprehension's save-the-loop-variable) is recognizer-derived once the
recognizer learned `GETLOCAL(oparg) = PyStackRef_NULL` → `Null` + `StoreLocal`. `RERAISE(0)` is a bespoke `Reraise`
marker with a new `reraise` control kind: it steals the exception off the stack, sets it raised
(`PyErr_SetRaisedException`), and jumps to *its own* error dest (an enclosing handler if the RERAISE is itself
protected, else the frame exit). `oparg > 0` (re-raise with a saved location) is refused.

**What runs now.** List/set/dict comprehensions execute natively. A comprehension that raises mid-iteration -
`[10 // x for x in xs]` with a zero, or `[int(x) for x in xs]` with a bad string (an exception from a `CALL` inside the
loop) - unwinds through the landing pad into the handler (which discards the partial container, restores the shadowed
loop variable, and RERAISEs), and the exception propagates out with the correct type/message and a traceback that
includes the jitted frame. The function is healthy afterward. 114 tests green; `make check` clean; 44 ops.

**Deliberately still out.** `try`/`except` needs the handler opcodes `PUSH_EXC_INFO` / `CHECK_EXC_MATCH` / `POP_EXCEPT`
(and `NOT_TAKEN`, already skipped) - Phase B, on the same edge machinery now in place; a try/except refuses as
`unsupported_op`, not a blanket table refusal. Comprehensions whose loop variable *shadows* a function local also emit
`LOAD_FAST_CHECK` (a read that raises `UnboundLocalError` on an unbound local - a bespoke error path, not a plain NULL
check), so those fall back for now. Neither is exception-machinery work; both are ordinary op coverage on top of it.
