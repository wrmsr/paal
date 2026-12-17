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

**Deliberately still out (of Phase A).** `try`/`except` needs the handler opcodes - Phase B, below.

### Exception handling, Phase B: try/except runs natively

On the Phase A edge machinery, `try`/`except` now compiles and runs - matched-and-handled, multiple handlers, bare
`except:`, `try`/`finally`, and the non-matching re-raise that unwinds back out of the frame.

**The exc-info opcodes.** An except handler manipulates `tstate->exc_info` (the interpreter's handled-exception stack -
what `sys.exc_info()` reads), which is genuinely interpreter-internal, so three small shims carry it: `paal_push_exc_info`
(PUSH_EXC_INFO - install the caught exception, hand back the previous), `paal_check_exc_match` (CHECK_EXC_MATCH -
validate the except type then `PyErr_GivenExceptionMatches`, returning an immortal bool), and `paal_pop_except`
(POP_EXCEPT - restore the previous). `CHECK_EXC_MATCH`/`POP_EXCEPT` are ordinary recipes over their shim; `PUSH_EXC_INFO`
is a bespoke `PushExcInfo` marker because it has two fresh outputs (the incoming exception moves up a slot as `new_exc`,
the previous is pushed below) - a shape the fixed-slot recipe walk doesn't model, so `_build_one` now exempts a set of
`_SELF_LOWERING` markers (the variable-arity / in-place / multi-output ops) from the output-production check.

**RERAISE's lasti path.** The cleanup handler re-raises with `RERAISE 1`, which restores `frame->instr_ptr` from a saved
offset below the exception so the propagated traceback points at the original fault, not the RERAISE. The landing pad
already pushes that offset (as a PyLong, when the handler is `lasti`); `_lower_reraise` reads it back via `PyLong_AsLong`
and `paal_set_instr_ptr` before re-raising. The lasti value lives entirely within jitted code (pushed by a pad, consumed
by a RERAISE), so a plain PyLong is fine - no need for CPython's tagged-int stackref. This is the first exercise of the
`lasti=True` landing pad that Phase A built but comprehensions never hit.

**What runs.** `int(x)` in a `try` with an `except ValueError` returns the handler value on a bad string and the real
value otherwise; a non-matching exception (`10 // 'x'` → TypeError under `except ZeroDivisionError`) unwinds through the
handler and out of the frame with the correct type and traceback; `try`/`finally` runs the finally on both the normal
and the propagating path. 117 tests green; `make check` clean; 47 ops.

**Still out (ordinary op coverage, not exception machinery).** `except X as e:` needs `DELETE_FAST`, and `LOAD_FAST_CHECK`
(shadowing comprehensions) - both want the same `UnboundLocalError`-with-variable-name path (a null-check that
conditionally raises). The `raise` statement needs `RAISE_VARARGS`. Adding an `UnboundLocalError` shim would unlock the
first two together; `raise` is its own small piece.

### UnboundLocalError guard: LOAD_FAST_CHECK + DELETE_FAST

One shim, `paal_unbound_local(tstate, frame, oparg)`, closes the pair above: it names `co_localsplusnames[oparg]` and
raises via `_PyEval_FormatExcCheckArg` with CPython's exact message (`"cannot access local variable '%s' ..."`, which
is `ceval.c`-private, so inlined). A new `CheckLocalBound(index)` intrinsic emits the guard - load the local, and if it
is NULL, sync + set instr_ptr + call the shim + take the op's `_error_dest` (so an unbound local inside a `try` routes
to the handler like any other raise). `LOAD_FAST_CHECK` = `CheckLocalBound` then the ordinary LOAD_FAST (load + DUP);
`DELETE_FAST` = `CheckLocalBound` then clear-the-slot + XCLOSE. Both are hand-authored recipes.

This lands **`except X as e:`** (the `as e` cleanup is a `DELETE_FAST`) and comprehensions whose loop variable shadows a
function local (the restore reads it back through `LOAD_FAST_CHECK`), plus any conditionally-assigned local. Verified:
the caught/handled paths run, and a genuinely unbound read raises `UnboundLocalError` naming the right variable, matching
the interpreter. 49 ops. (The old `del x` "unsupported op" test canaries moved to `import os` / `IMPORT_NAME`.)

### Debugging convenience: @compile_under_instrumentation + shared test helper

To single-step the compiler itself in a debugger, `@compile_under_instrumentation` (see `paal/marks.py`) marks a
function to be jitted even while a tracer is active. All the little JIT-fodder functions in the e2e tests now carry it,
and the per-file `_native`/`_wait` helpers were consolidated into `paal/testing.py` - whose `wait_compiled` disables its
timeout under instrumentation, so a paused debugger never makes a compile-wait give up early. (The mark lives in the
target's `co_consts` - local to the exact code the JIT compiles, no global registry; see that module's docstring.)
