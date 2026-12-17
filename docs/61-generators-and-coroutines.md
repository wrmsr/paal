# 61. Generators and coroutines

*2026-11-12. Three more real programs said where the first one could not: a third of the JSON stream package's time
was in frames paal did not compile at all. A generator's code - `yield`, `yield from` - a coroutine's - `await`,
`async for`, `async with` - and an async generator's are compiled now, in both tiers. Also here: what the warm-up of
a real program looks like, measured, and a statement about it in doc 59 corrected.*

## Three more real programs

`bench real` had one program (docs/48), and every choice since doc 49 was steered by it. `paal/tools/bench_real.py`
has four now, the new three each a different kind of code out of the same library:

- `marshal` - an object graph of dataclasses marshaled to dicts and back: reflection-built marshalers walked by
  type, `isinstance`, dataclass construction.
- `json_stream` - a JSON document parsed and rendered by the stream package: a lexer, a parser, a builder and a
  renderer, each a generator pipeline over the last.
- `sql_render` - a query built from small immutable nodes and rendered: method dispatch by node type through
  closures and `*args, **kwargs`, string assembly.

And `python -m paal.tools.bench_real warmup [workload]` prints a program's time per call, window by window, from
`install` until the JIT has been idle for two windows, with how far behind the interpreter the run is in work done
and when it draws even.

## The warm-up, measured

Doc 59 said a process runs 1.6x slower than the interpreter until the optimizing compiles land. That was a guess
from `bench real`'s two columns. The curve of `http_ping` (one compile thread, threshold 1, this container):

| after install | time per request | against the interpreter |
|--------------:|-----------------:|------------------------:|
| 10 s          | 541 µs           | 1.18x                   |
| 30 s          | 486 µs           | 1.06x                   |
| 60 s          | 440 µs           | 0.96x                   |
| 110 s         | 416 µs           | 0.91x - even in requests served so far |
| 300 s         | 381 µs           | 0.83x                   |
| 430 s         | 309 µs           | 0.69x - the queue idle  |

It starts at 1.18x and nothing in it is the baseline tier's 1.63x: the queue takes the hottest code first and its
tier-ups ahead of first compiles, so the hot path is optimized within the first minute. The 1.18x has a name. With
the threshold out of reach - every frame interpreted, the eval-frame hook installed - a request is 525 µs against
446: the hook alone, which under PEP 523 turns every Python-to-Python call of interpreted code from a frame pushed
inside the eval loop into a C call through the hook. That is the price of whatever is not compiled yet - and of
whatever never is.

## What was never compiled

`python -m paal.tools.bench_real picture json_stream`: the tier of each of the program's hottest functions.
`_render`, `feed`, `yield_events`, `render`, `_render_value` - a quarter of the interpreter's self time, the five
after the lexer - had none. They are generators, and the frontend refused the first opcode of each:
`RETURN_GENERATOR`. A generator's frame ran interpreted, at the hook's 18% on top.

## A frame entered more than once

A function's native code is entered once per frame, at its first instruction. A generator's frame is entered once
per *resumption*, and what it needs is small, because of how the baseline was built (docs/9): at every block
boundary everything live is in the frame - locals and operand stack in `localsplus`, nothing in a register that
outlives the block. So:

- **`YIELD_VALUE` and `RETURN_GENERATOR` end their blocks** (a control kind of their own, `yield`), and the block
  after each is a *resumption point*: the instruction the frame's `instr_ptr` names when the generator is next
  resumed - after the `RETURN_GENERATOR` the first time, after the `YIELD_VALUE` it was suspended at from then on.
- **The prologue dispatches** on `frame->instr_ptr`: a compare per resumption point, into that block, whose operand
  stack is as the frame has it - the sent value on top, pushed by whoever resumed. An `instr_ptr` that is none of
  them is not a place this code knows: the frame goes to the interpreter untouched.
- **A yield leaves the frame as ceval's `YIELD_VALUE` leaves it** - `instr_ptr` at the next instruction (the
  `RESUME`: where `gen_close` looks, to know whether the suspension is inside a `try`), the stackpointer below the
  value - and returns the value, an object of its own, with a tag bit set. The runtime, seeing the tag, does the
  rest in ceval's order instead of tearing the frame down: the generator's state, the exception state it lent the
  thread taken back out of the chain, the frame unlinked. What `gen_send_ex2` asserts on return is exactly that.
- **The function's own call is not the native code's**: `RETURN_GENERATOR` makes the generator and copies the frame
  into it. The runtime never enters native code with a generator function's thread-owned frame. When
  `RETURN_GENERATOR` is the code's very first instruction - no cells to make or free variables to copy first - the
  runtime does it itself (`paal_rt_make_generator`: `_Py_MakeCoro` with the frame current, as a coroutine's origin
  tracking expects, `_PyFrame_Copy`, the thread's frame popped); otherwise, or with the recursion depth exhausted or
  no memory, the interpreter does, from the frame's start.
- **`throw()` and `close()` are the interpreter's** - the hook has always given it any frame resumed with an
  exception - and it may run any part of the body before the next yield. Nothing depends on who suspended a frame:
  it is the same frame state either way, and the next plain resumption is native again. So is a deopt mid-body.

Nothing of the optimizer's needed changing. Its analyses that keep values out of the frame - deferred locals,
carried loops, inlined bodies - already refuse a generator or cannot contain a yield, and the lowering refuses
outright if one ever does.

## `yield from`, `await`, `async for`

`yield from` is a loop around `SEND`: send the value to the receiver; what it yields goes out through a
`YIELD_VALUE 1`; when it finishes, its return value is the expression's. Under an eval-frame hook ceval's `SEND`
takes its general path - the receiver's `tp_iternext` for `None`, else its `send` method - and `paal_send` is that,
with `_PyGen_FetchStopIterationValue` telling "finished" from "raised". With one exception: a receiver that is
itself a generator or coroutine object - what ceval's `SEND_GEN` exists for, and cannot be used for under a hook -
is sent to through its `am_send`, the function both `send` and `__next__` are, which answers with a status. The
general path makes a `StopIteration`, raises it, catches it and takes it apart again for every `await` that
completes: a fifth of the instructions of a chain of awaits. The `YIELD_VALUE 1` leaves the generator
"suspended in a yield from" with the receiver on top of its stack: where `throw()`, `close()` and `gi_yieldfrom`
look for it. `CLEANUP_THROW`, the handler of an exception thrown into that suspension, is reached only by a
`throw()`: a deopt point, never lowered.

A coroutine is the same frame with other callers - an event loop's task instead of a `for` - and `await` is
`GET_AWAITABLE` and the same `SEND` loop. `async for` adds `GET_AITER`, `GET_ANEXT` and `END_ASYNC_FOR`, the handler
that ends the loop on a `StopAsyncIteration` and re-raises anything else; `async with` is `LOAD_SPECIAL` and awaits,
which were there. An async generator wraps what it yields (`CALL_INTRINSIC_1`, there too) and is driven by its
`asend` objects, through the same `gen_send_ex2`.

## What it does not do

- **Each resumption still arrives through `gen_send_ex2` and the hook.** ceval, without a hook, pushes a
  generator's frame from `FOR_ITER` and `SEND` inside its loop; under PEP 523 it cannot, and neither does this. A
  `for` over a compiled generator is `tp_iternext`, `gen_send_ex2`, the hook, the dispatch. The body is native; the
  step into it is not short.
- **A call is still a call.** The step into a generator is as long as any call into native code, which is long:
  see "What a call costs" below.
- **A generator's locals are never deferred** (docs/48, 58) and a loop with a `yield` in it is never carried.

## What a call costs

Compiling generators put a number on something the earlier logs circled (docs/54, 56): `gen_pipeline`, generators
all compiled, runs no faster than the interpreter. Stepped (`paal.tools.footprint`), a non-inlined call of a small
Python function costs about 365 instructions under paal - some 60 at the call site, 96 in `paal_call_known` (the
frame pushed, the arguments moved), 168 in `paal_rt_eval_pushed_frame_known` (the checks, the recursion counts, the
frame linked, the native entry, and 57 of them the frame's teardown), the callee's own prologue - where the
interpreter, which pushes a frame inside its loop, spends about 130. The eval-frame hook itself is 117 instructions
per entry. Loops that do nothing but call run *more* instructions under paal than interpreted: 1589 against 1245 a
call for a plain function, 1686 against 1224 for a method, 3775 against 2929 through a `*args, **kwargs` wrapper.

On the real programs that is a quarter of `sql_render`'s instructions, a sixth of `marshal`'s and `http_ping`'s -
in paal's own call helpers and the frame functions under them. They are faster than the interpreter all the same
because of everything that is not a call, and because the calls that are inlined cost nothing. No one piece of the
365 is waste - it is small bookkeeping on either side of three C boundaries - so the next step is not a trim:
either more calls inlined (which bodies are refused, and why, has never been counted), or the frame pushed and torn
down by generated code that knows what is in it.

## CPython's own tests

`python -m paal.tools.soak [test modules]`: each module of CPython's test suite in a process of its own, three
rounds over (so that the later rounds run on compiled code), once plainly and once under the JIT; what is reported
is what differs. `test_generators`, `test_genexps`, `test_yield_from`, `test_generator_stop`, `test_coroutines`,
`test_asyncgen`, `test_contextlib`, `test_contextlib_async`, `test_itertools` - 576 tests, three rounds each, six to
eight hundred compiles a module - run the same as plain.

Run wider - a hundred and nine modules, fourteen and a half thousand tests - it found two bugs older than this
document, one of them a reference lost on every `f(*args, **kwargs)` whose `*args` the stack owned. That is doc 62's
story, with what the modules that still differ are.

## Numbers

`python -m paal.tools.bench glue2`, this container (22 cores, nothing else running), the tree at the end of the day
(40c5040):

| workload     | ceval ns | baseline ns | opto ns | opto/ceval |
|--------------|---------:|------------:|--------:|-----------:|
| gen_pipeline |   38,893 |      56,292 |  41,894 |      1.08x |
| await_chain  |  240,017 |     399,591 | 228,063 |      0.95x |

`gen_pipeline` - three generators, each a loop over the last - is every instruction of its bodies native and a
call's worth of machinery per item per stage: slower than the interpreter, which resumes a generator from `FOR_ITER`
without leaving its loop. `await_chain` at the commit that first compiled coroutines (dccb0c4) was 1.60x; sending
through `am_send` (399ed14) made it 1.00x, and the runtime making the coroutine object itself (d4d28ce) 0.91x - each
measured with the same command at that commit.

The program that asked for all this, `python -m paal.tools.bench real`: `json_stream` went from 0.87x with its
generators interpreted (73df375) to 0.78x, where it is at the end of the day too (the table in docs/62). A lexer,
parser, builder and renderer as four generator pipelines is `gen_pipeline`'s problem with real work in between.

## Tests

`test_generators.py`, everything against the interpreter running the same source: twenty-five shapes of generator
and generator expression drained to their ends (return values, errors, a `StopIteration` raised inside); `send`,
`throw` caught and not, `close` with a `finally` and a `with`, a generator not started; `gi_frame`, its line and
locals - written through between resumptions - and the generator's state; a generator resuming itself; the
traceback through one; a deopt mid-body; one generator resumed from four threads in turn; two hundred dropped while
suspended inside a `try`, nothing leaked; reference counts. `yield from` over generators, lists and iterators, six
deep, with `send` through it; `throw` and `close` into a delegating generator, the receiver catching or not.
Coroutines: awaits, `gather`, an async generator and a class with `__anext__` under `async for`, `async with` with
and without an error, `asend`/`aclose`, a timeout, a cancellation.
