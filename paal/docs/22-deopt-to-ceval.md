# 22 — deopt to the interpreter (fall-back-to-ceval)

Frame resumability has two halves: **resume the frame in the interpreter** (hand it to ceval at an offset) and **enter
JIT code at an offset** (an `instr_ptr`-dispatch prologue). This builds the first — the tractable, immediately useful
one — because it *is* the optimizing tier's fall-back-to-ceval escape hatch, and it is cleanly testable today. The
second half's only real exerciser is generators (a large, separate feature) or the opto tier itself, so it is deferred.


## The mechanism

At any chosen bytecode boundary, the JIT can **bail to the interpreter**. It materializes the frame — which, in the
eager-localsplus baseline, is *already* the true interpreter state at every instruction boundary — so this is just:

- `sync_sp(depth)` — `frame->stackpointer` at the live operand depth,
- `set_instr_ptr(offset)` — `frame->instr_ptr` at the resume instruction,
- `return PAAL_DEOPT_SENTINEL`.

The **sentinel** is the load-bearing detail. A first attempt had the generated code *call* `_PyEval_EvalFrameDefault`
directly and return its result — which crashed on the exception path. The reason: `_PyEval_EvalFrameDefault` runs the
frame's *whole* lifecycle, and on an uncaught exception it clears and pops the frame itself; the eval-frame hook then
tore the (already-dead) frame down a second time → use-after-free.

The fix routes the hand-off through the hook. The generated code returns a distinguished non-`PyObject` sentinel (the
address of a static, never a real object). The hook recognizes it and delegates:

```
result = entry(tstate, frame, code_state);         // the JIT
if (result == PAAL_DEOPT_SENTINEL) {
    return _PyEval_EvalFrameDefault(tstate, frame, 0);   // ceval resumes from instr_ptr and OWNS the lifecycle
}
// ...normal JIT result: the hook does its own teardown...
```

So on a deopt the interpreter owns the frame's lifecycle end-to-end (teardown on both return and exception), and the
hook does *not* double-tear-down. `current_frame == frame` and `frame->previous` are already linked, exactly as ceval
expects at entry — the same shape the hook uses for its normal "not compiled → delegate" path.


## Why this is the right primitive

- It is what the **optimizing tier** will emit at a guard-fail point it can't handle inline: materialize + sentinel, and
  the interpreter takes over. The tier is then free to explode/rearrange the CFG however it likes, knowing any point it
  can map back to a bytecode boundary + localsplus state is a valid bail-out.
- It needs *no* new frame-reconstruction machinery — the eager-localsplus baseline already keeps the frame valid at
  every boundary. That is, again, the dividend of building the dumb correct executor first.
- Exposed as a compile option (`codegen(deopt_at={offsets})`) that runs the block prefix in the JIT then bails — both a
  test hook and the exact primitive the tier reuses.


## Proven (`paal/tests/test_deopt.py`)

Compile a function with a `deopt_at` offset, attach the machine code by hand, and check the JIT-run prefix plus the
ceval-resumed remainder equal the interpreter's result:

- straight-line (prefix in JIT, `y = x*2; return` in ceval),
- **live operand stack** at the boundary (deopt at the second op of `(a+b)+(b*c)`, at every binop position),
- **mid-loop** (ceval finishes the `for` loop from the deopt point),
- **exception** raised in the ceval-resumed remainder propagates correctly (the case that exposed the double-teardown).


## What's next

The other half — **entering JIT code at an arbitrary offset** (an `instr_ptr`-dispatch prologue) — is what deopt-*to-
baseline* and generator/coroutine support need. Its natural exerciser is generators, whose frame lifecycle
(`RETURN_GENERATOR` creating the coro, `YIELD_VALUE` suspending, resume via `SEND`) is a large feature in its own right.
Deferred. With deopt-to-ceval in hand, the optimizing-tier carveout (next) already has a correct, complete fallback.
