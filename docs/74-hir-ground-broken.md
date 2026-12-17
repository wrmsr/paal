# 74 - hir: ground broken

2026-11-18. Six hours, on your own, after the assessment of docs/73 and your answers to it: break ground on the
engine docs/73 describes. Hosted on the hook runtime first, hookless soon and switchable at install; sync first
without closing the door on async; nothing unsound; arm64 kept working; and work that can be verified in the small.

Every number has its command. Instruction counts are single-stepped on amd64, against the PGO+LTO interpreter; the
count *inside generated code* is the same to a few instructions from run to run and whatever else the machine is
doing, and that is the figure quoted (the whole-process count per trip moves by ten or twenty). Each table of
timings says what else the machine was doing when it was taken.

## The short version

1. **There is a third engine, `paal/hir`, and nothing hot is refused by it.** `install(engine='hir')`. Bytecode is
   lifted to a typed SSA graph with frame states; what the profile supports becomes typed instructions on machine
   numbers and guarded loads; *everything else stays the bytecode instruction it was* and is lowered by the
   baseline tier's own lowering, one instruction at a time, on a frame the graph has put in order first. So the
   engine covered every opcode the baseline covers on its first day, and "typed" grows instruction by instruction
   without a coverage cliff. On the bench suites, of the 93 functions that get hot, 91 are its own and none is
   refused; two left its code often enough to be handed to the built-in tier, which is what the storm policy is
   for (before the plans of item 3 were shared it kept all 93; I did not look at which two, or why). Its compiles
   cost about what the built-in optimizing tier's do: 25 s and 693 KB of code against 20 s and 613 KB, the 25 on
   a busy machine - `./python x/hircensus.py`, and `--builtin` for the other column.
2. **docs/73's example is the shape it asked for.** `sum_totals` - a loop over frozen dataclasses calling a
   method that multiplies two fields - is, in hir's code, guards, two field loads, a multiply and an add, with the
   accumulator a machine int in a register and the method's body in the loop: **196 instructions of generated code
   a trip and nothing called or allocated; the built-in optimizing tier's is 277 of generated code and three calls
   out a trip** (two `PyLong_FromSsize_t`, a `Py_DecRef`) - some 190 against some 470 all told
   (`./python x/hirsteps.py sum_totals`).
3. **On real programs it was well behind until the last hour, and why is measured.** I measured loops first and
   programs last. The `real` bench suite four ways, as first taken: the built-in tier 0.72-0.86x of the
   interpreter's time; hir behind the hook 1.10-1.81x. Single-stepped (`./python x/hirfoot.py sql_render`), one
   request was 1.73 million instructions under the built-in tier and 2.56 million under hir - and *the generated
   code ran the same number in both* (293 thousand). The rest was what generated code calls: an instruction hir
   does not type was lowered as the *first* tier lowers it, and the optimizing tier has years of plans for exactly
   those. They are per instruction, so they could be handed over: `codegen(plans_out=...)` now gives hir's
   embedded lowering that tier's caches, known calls and call plans for whatever the graph leaves as it is.
   **One request of sql_render is now 1.79 million instructions under hir - 1.03x the built-in tier's**; the
   other three programs 1.06x, 1.10x and 1.15x. So: level with the built-in tier on glue code, to within what is
   left to find, and ahead of it where hir's own typed code applies. And by the clock, taken again as the block
   ended: **hir behind the hook runs the four programs in 0.74-0.94x of the interpreter's time (it was
   1.10-1.81x); the built-in tier in 0.71-0.84x; hir with no hook in 0.82-1.02x.** Section 8 has the account.
4. **It runs with no eval-frame hook, chosen at install**: `install(engine='hir', hookless=True)`. The interpreter
   then pushes frames in line as it does with no JIT; a function's compiled code is reached through the function's
   own `vectorcall`; the interpreter's frames are counted by `sys.monitoring`. Functions are given the entry in
   batches - at most every 50 ms, only when some are waiting, all inside **one** stop-the-world, on the existing
   compile thread - each exactly as `PyFunction_SetVectorcall` would be (section 6). The two existing engines are
   untouched by it.
5. **Generators and coroutines are compiled** (under the hook): entered through a dispatch on where the frame was
   left, typed between yields like anything else. Exception handlers are blocks of the graph. `asyncio` code is
   this engine's - `paal/hir/tests/test_generators.py` drives coroutines by hand and under `asyncio.gather`.
   Without the hook a generator's *body* is the interpreter's (nothing sees its resumption but the hook): the
   one thing hookless gives up, and why the switch is yours to set per program.
6. **Two live bugs in the default engine are fixed** (3ecaa64): a body spliced into a caller went on being run
   after its function's `__code__` was assigned, and `PyFunction_SetVectorcall` was ignored by every path of the
   runtime that pushes a function's frame itself. Nine tests.
7. **How it was kept honest.** Every test of the engine holds a function to the interpreter's outcome four ways:
   compiled; compiled so that one guard *always* leaves, once for every guard it has; compiled so that each
   cold path that can run Python is always taken; and compiled in the other of its two frame modes (section 4).
   The built-in engine's black-box suite runs under it (`--engine hir`, and `--engine hir --hookless`), as does
   the soak. Section 8 has what passed, on what tree, and what did not.
8. **One crash is not fixed, and that is the first thing to do next.** The full soak under hir on cfc27da:
   111 modules, 110 the same as plain, and `test.test_dynamic` died of a segmentation fault while the unittest
   loader was listing a class's test methods. 436 reruns went by before it died again; then, on that tree under
   gdb, three times in 490 runs. All three are one fact: **in the frame of the loader's closure, operand-stack
   slot 0 holds `frame + 8` - an address inside the frame itself - where an object should be** (the receiver of
   `self.testNamePatterns`, twice; the callable of a one-argument call, once), and whatever is handed it calls
   through garbage. What stores that value there, or fails to store over it, I did not find: the dumps came in
   the block's last fifteen minutes. Section 8, "One crash". **Until it is found, the engine is not sound by
   this project's own standard, and I would not run anything that matters on `engine='hir'`.**
   *(Found and fixed since: docs/75. It was not the engine's - the compiler had been handed the program's `len`.)*
9. **Your questions** - `super()`, `globals()`, the NULL stack pointer, the watcher knob, async, "every opcode" -
   are answered in section 9. Short forms: zero-argument `super()` is *already* the two-argument form in 3.14's
   bytecode wherever it is followed by an attribute; `globals()` in a spliced body is a constant; the NULL stack
   pointer is one collection's worth of deferred objects kept, never reached by this design; the stop-the-world
   in a watcher can be a knob and is not built yet.

What is not done is section 10. The largest items: a spliced body must be pure (it reads, computes, branches
and returns; a way through it that raises is the interpreter's; it makes no call that is not itself spliced, and
its ways may not meet again - so no loop, no `if` that falls through), watchers are not used at all (every
assumption is a guard), and the graph has no passes yet - what is good about the code comes from the lifter.

## 1. The two bugs (3ecaa64)

Both were in my assessment; you said to fix them without spending long.

*A spliced body after `f.__code__ = ...`.* The inline guard compared the function's address. Assigning a
function's code changes neither that nor the version of the type the function is found on. CPython clears the
function's own version on any such change (`func_clear_version`: to `FUNC_VERSION_CLEARED`, for good), and a
function made by `MAKE_FUNCTION` has its code's version. So a spliced body now also compares the function's
32-bit `func_version` with the code's `co_version` it was planned with (`InlinePlan.func_version`,
`_guard_function_version`), in all four plans; a function with no valid version is not spliced.

*`PyFunction_SetVectorcall` ignored.* Every path of the runtime that pushes a frame for a function itself -
`paal_rt_call_py`, the direct-call paths, the `*args` path, known calls, getters, constructors' `__init__`,
record constructors - now first asks whether the function is still called the default way
(`paal_function_is_plain`), and makes the ordinary call if not. The default vectorcall is read off a function
made for the purpose at start-up (`_PyFunction_Vectorcall` is not exported).

`paal/tests/test_function_as_made.py`: nine tests, both engines.

## 2. The engine as built

```
bytecode --lift--> graph (typed SSA, frame states) --lower--> MIR --pyqbe--> pyasm
                     ^ profile                       ^ baseline lowering, per generic instruction
```

`paal/hir`: `ir` (values, ops, graphs, frame states, a verifier, a printer), `lifting` (the lifter),
`lowering` (graph to MIR), `profiles` (what a compile asks of how the code has run, and the runtime's attribute
plans), `runtime` (the compile, and the engine the runtime calls), `passes` (the interface; no pass yet),
`testing`, `tests`. About 4,500 lines and 2,000 of tests. `./python x/hirshow.py sum_totals` prints a graph.

**Values and representations.** A value is a stack reference (`ref`), a machine int (`int`: compact, under 2^30
in magnitude, in a 64-bit register), a double (`float`) or a flag (`bool`). Phis at joins; a loop's phis are
decided when its first block is lifted, from what the loop stores to (read off the bytecode, exactly) and what
the profile says those stores are.

**Typed, today**: int and float `+ - * /` and comparisons (mixed int/float included), `bool` tests and `not`,
`is None` branches, locals, constants, stack shuffles; attribute reads of instance values and `__slots__`
members; method reads; calls of methods and of functions read off a global, where the body only reads, computes,
branches and returns (section 3). Each typed instruction that can fail carries the
frame as the interpreter would have it at its bytecode instruction (`FrameState`), and failing is *leaving*:
the frame is put in order - machine numbers given objects only now, on the cold path - and the interpreter goes
on from that instruction (the runtime's deopt, docs/22).

**Everything else is `Generic`**: the bytecode instruction itself, lowered by `paal.baseline.lowering` (a
subclass, `_Host`, driven one instruction at a time) on a frame made exact for it - with the built-in optimizing
tier's own plan for that instruction where it has one (a cache, a known call: section 8). The hot path pays for
the frame only where an instruction needs it.

**What the lifter keeps true** (the header of `lifting/lifter.py` says it in full):

- *Locals are in the frame, except those pending.* A local the result of typed arithmetic is stored to gets no
  object: its value is a machine number, its slot keeps showing what it showed (something whose release runs
  nothing). It gets its object before anything that can look. Round a loop it is a phi. A loop's own temporary -
  first stored to *inside* the loop, so with no value on the way in - is a phi too, with a flag that goes round
  with it saying whether the number is its value yet (`FrameState.live`); without that, such temporaries were
  given objects at every back-edge and `temps` took some 512 instructions a trip all told instead of some 160.
- *A pending local's object is one object.* Where its slot already shows an int or float of exactly its value
  (bit for bit), that is the object: so an argument the loop never changes comes back as the caller's object,
  and a local not stored to between two looks is the same object both times - as in the interpreter. A second
  name for it (`y = x`), a reference kept on the stack, its return, all go through that one object.
- *The operand stack is virtual until an instruction needs it in the frame.*
- *An object is given up on a path of its own where that can run Python.* `for x in xs` stores a new `x` every
  trip, and the old one's release may deallocate it - a finalizer, a weakref callback. The store is a swap, and
  the release (`Release`) is a few instructions where it runs nothing (a new primitive, `SrCloseFast`: tagged,
  immortal, this thread's and not its last reference, or another thread's whose shared count merely drops -
  `paal_close_shared_quiet`, the non-deallocating half of `_Py_DecRefShared`), and a cold path that puts the
  frame in order first otherwise. Without it the loop variable alone made every pending local an object each
  trip.
- *Two baseline instructions run Python only on a side path* - a back-edge's periodic check, `FOR_ITER` where
  the iterator is not a list, tuple or range. They run with locals pending; the lowering writes them back on
  that path alone, through the hooks the baseline already had for its own deferred locals (docs/48).

**Hosting.** `HirEngine.hosted = True`: the built-in first tier runs and records (so `install(engine='hir')`
turns `specialize` on), and a tier-up request is hir's. A compile that left a call a call because its callee
had no profile yet asks to be made again, up to three times. A function whose code leaves 64 times is compiled
again in the other frame mode (section 4), and after 64 more is the built-in optimizing tier's.

## 3. Attribute reads and spliced calls

`LOAD_ATTR` where the profile has one receiver type is planned by the runtime's existing planners
(`_rt.plan_instance_attr`, `plan_slot_attr`, `plan_instance_method`, and the dict-less resolver): CPython's own
specialized forms, guard for guard.

- `GuardType`: the type's version tag (unique to the type as it is, so it says which type).
- `LoadField`: the instance's values still inline, the value there, and a counted reference taken with
  `_Py_TryIncrefCompareStackRef` - it fails if another thread replaced the value meanwhile.
- The method form pushes the function itself beside its receiver; `GuardUnshadowed` is
  `LOAD_ATTR_METHOD_WITH_VALUES`'s pair (values inline, the class's shared keys at the planned version).
- `CALL` of such a function, where its body only reads, computes and returns, is that body (`GuardFunction`:
  the function's version, as in section 1). **The body has no frame.** Its locals and stack are values only;
  whatever of it leaves, leaves *from the call* - the caller's frame as the call found it, the interpreter making
  the call itself - which is sound because nothing in such a body can be seen from outside until it returns.
  What the body still holds is given up on the way out (`FrameState.drops`), and the reference-count tests hold a
  token's count fixed across every forced way out.
- The body may branch, as long as its ways never meet again: a guard clause, `return a if c else b`, a cold path
  that raises (`test_branching_bodies.py`). Each way that returns ends in the caller, and they come together in a
  block after the call with the result a phi. A way that can only raise is not lifted at all: it is a way out to
  the interpreter at the call, which raises as the call does. A branch must be on something typed: a comparison
  of numbers, `is None`, or a bool - `TO_BOOL` of what the profile has only seen be a bool is now a guard and a
  flag (`BoolOf`), in a body or not.

- A **function called through a global** is spliced the same way (`test_globals.py`): the `LOAD_GLOBAL` stays
  what it is, reading through its cell, and is followed by a guard that what it read is the function the compile
  found there (`GuardIs`); the `CALL` then sees the function. Rebinding the global is seen at the next call. This
  also put a function with no receiver in front of the call-splicing code for the first time, and its arity test
  was wrong for that case (it counted a receiver that was not there): found by the test written for it, before
  anything ran on it.
- A spliced body **steps aside for monitoring of its own code**. `sys.monitoring.set_local_events` on a callee
  moves nothing the caller's code looks at; a body in the caller would swallow the callee's events. The function's
  guard also asks that nothing monitors its code (one load and a branch where nothing ever has). The built-in
  suite's `test_a_monitored_callee_runs_in_the_interpreter` found this, the moment its callee became spliceable.

A guard already passed for a value is not repeated until Python may have run. That is the same race the
built-in engine's bodies already accept and CPython's own specialized instructions have in miniature (a class
changed by another thread between the guard and the load it covers reads as if the load came first); the
stop-the-world watcher of section 9 is what would make longer guard-free stretches strictly sound.

The class-mutation tests (`test_objects.py`): a method replaced on the class, an instance attribute shadowing
it, the function given other code, a property put over an instance value, `__class__` assigned - each is seen
on the next call.

## 4. The frame, and who looks at it

Python that runs inside a call can write the caller's locals: through `frame.f_locals` (PEP 667), which takes
a frame *object*. So after each generic instruction that can run Python the code asks one thing - does this
frame have a frame object now (`GuardNoFrameObject`: one load, one branch) - and leaves if so. That is what
lets a value read from a local stay known across a call, and a machine number stay one.

It is the wrong wager for a frame that *is* looked at, and I found out how common that is only when the
generators went in:

- an exception passing through a frame makes its frame object (the traceback's). Every generator has a handler
  (the one that turns `StopIteration` into `RuntimeError`), so every exception out of a generator lost the wager;
- anything that walks the stack makes frame objects for what it passes: `logging` does, to find its caller.

Such a function left on every call; after 64, it went to the built-in tier. So there are two modes, and the
second is chosen by the first's failing (`observed`, the engine's storm policy): **nothing is asked; after
whatever can run Python the frame is read again**, locals and stack, as the baseline reads it. Pending locals
then live only between such points. `test_frames.py`: a loop that catches `KeyError` on most trips, and one whose
callee walks the stack, both end `observed`, stay hir's, and stop leaving. Every differential test in the
package runs in both modes.

**On the NULL stack pointer** (your question; `gc_free_threading.c`, lines 487-492 and 1150-1157 of 3.14.10's):
a frame whose `stackpointer` is NULL is skipped by the collector, and *that collection* then treats every
object with deferred reference counting as reachable - functions, classes, and what they reach. So yes: any
thread, any one frame. But it is per collection, not sticky, and CPython itself does it (when a collection runs
during a `PyStackRef_CLOSE`, GH-129236). It is not a showstopper and this design never reaches it: a frame's
stack pointer is always valid here, and what the collector reads below it is always a real reference or
nothing, because every instruction that can reach a collection puts the frame in order first - which the
generic instructions need anyway. Typed code between two such points holds references in registers only, and
nothing in it can collect (making an int or a float does not). The price is the stores at calls, not in
straight-line typed code. A spliced body has no frame to scan at all; that is why it may not contain a point
where a collection can run until its references have somewhere to stand (section 10).

## 5. Generators, coroutines, handlers

A generator's code is entered once per resumption, wherever its frame was left - by this code or by the
interpreter, which may have run any part of it meanwhile. That is the baseline's scheme (docs/61) and the
graph's first block is it: `Dispatch`, on the frame's `instr_ptr`. A block entered that way knows nothing of the
frame but its stack's depth: locals unknown, stack read from the frame. `YIELD_VALUE` leaves the frame as the
interpreter leaves it; `SEND` is the baseline's; `RETURN_GENERATOR` and `CLEANUP_THROW` are the interpreter's.

An exception handler is entered the same way, from the baseline's landing pad. `RAISE_VARARGS` and `RERAISE`
are the baseline's, natively.

Both make a loop that is entered somewhere other than its first block. Such a loop keeps nothing across its
first block that was known before it: every local is a phi or read from the frame (`_scan_loops`). The verifier
caught the first version of this as a value used where its definition did not dominate - which is what it is
for.

What that buys: a running total stays a machine float between two yields and gets its object only where the
frame is left (`test_a_number_stays_one_between_yields`); a coroutine's arithmetic between two awaits is typed.
What it does not buy yet: anything across a yield. That is a pass, not a redesign - a resumption block can
re-establish what the code before the yield knew, behind guards.

## 6. No hook

`install(engine='hir', hookless=True)` - at install, for the session; a session of one kind must be shut down
before one of the other is installed (it says so). `paal/hookless.py` has the account; in short:

**Entry.** `paal_vectorcall_entry` is `_PyFunction_Vectorcall` with one line changed: it pushes the frame as
`_PyEval_Vector` does and evaluates it with what the hook would have (`paal_eval_frame`). With no session
installed that is the interpreter, so a function that keeps the entry after shutdown is called as it always was.
The runtime's own frame-pushing paths treat the entry as the default (`paal_function_is_plain`), so compiled
code calling a function with the entry still takes the direct path.

**Counting.** `sys.monitoring`, the optimizer's tool id, `PY_START`, global. The callback is C
(`_rt.hookless_start`): it counts the frame's code toward a compile as the hook did; where the code is compiled
already it has found a function the interpreter still runs itself, and puts it down (a set, under a mutex) to
be given the entry; for a code object nothing will come of, it answers `DISABLE`. The runtime's "is somebody
monitoring this code" test, and the compiler's refusal of instrumented code, both disregard paal's own event.

**Giving the entry.** You were right that the store is no benign race (gh-154821; `PyFunction_SetVectorcall`
stops the world itself). `_rt.swap_vectorcalls`: takes the set, `_PyEval_StopTheWorld` once, and for each
function does by hand what `PyFunction_SetVectorcall` does - `func_version` to `FUNC_VERSION_CLEARED` if it was
valid (so that no specialized call site goes on pushing its frame in line), then the store - and starts the
world. A function given a vectorcall by the program meanwhile is left alone. It is called from the first compile
thread's loop, between compiles: at most every `SWAP_EVERY_S` (0.05), and only when `pending_swaps()` is not
zero. No new thread. `_RUNTIME.swaps` counts batches and functions.

The functions put down are held **weakly**. The first version held them, and the soak said why not: CPython's
`test_list`, `test_tuple` and `test_scope` each drop a closure and expect what it held to be gone at once, and it
was alive until the next batch.

**What it costs and what it leaves.**

- A function's first calls, until it is compiled and given the entry, each make a monitoring callback. After
  that the interpreter never starts its frames, so there are none.
- Functions are per object and code is per code object: each closure made from compiled code is seen the first
  time the interpreter runs it and given the entry with the next batch. A program that makes a closure per call
  and calls it from C a few times will keep the batches busy. It needs a policy (count the functions a code
  object has had; leave the prolific ones to the interpreter) - not built.
- A function reached only from compiled code is never seen by the interpreter, never put down, and never needs
  the entry: compiled callers push its frame and run its code directly.
- A generator's or coroutine's body is the interpreter's: `gen_send_ex2` evaluates its frame, and no function's
  entry is in that path. Functions of that kind are not given the entry. For async under no hook there is one
  seam I know of: the `tp_iternext` / `am_send` slots of the generator and coroutine types, replaced under a
  stop-the-world at install by wrappers that enter compiled code. Not built; said so you can weigh it.
- `uninstall` does not put the default vectorcall back (the entry falls through to the interpreter) and a
  cleared version stays cleared, so such a function's calls are no longer specialized by the interpreter after a
  shutdown. Restoring both is a list of weak references and one more stop-the-world.
- The optimizer's monitoring tool id is paal's while such a session is installed; a program that wants it for
  itself cannot have both (install says so and leaves nothing installed).
- The interpreter is CPython's own again, quirks included. One the tests found: a property's getter given another
  vectorcall is still run as it was once the read is specialized (`LOAD_ATTR_PROPERTY` pushes its frame and
  asks nothing). Plain CPython does the same; under the hook that instruction never runs, and the getter's
  vectorcall is honoured.

What an engine with no hook does not pass of the built-in suite, for these reasons, is listed with them in
`paal/hir/tests/hookless_suite_skips.txt`.

`x/hirbench.py` times the suites four ways (interpreter, built-in tier, hir, hir with no hook).

## 7. What stops this design covering an opcode: nothing structural

You asked that this not get stuck where others did. The property to hold on to: **an instruction is typed or it
is itself**, and both are always available. Typed instructions are added one at a time, each with a frame state
and so a way out; what is not typed runs as the baseline runs it, on a frame the graph makes exact. There is no
"region" that must be all one thing - a design that needs every instruction of a loop or a body to qualify is
what got stuck before (the loop carry, the float locals, the pure spliced body).

Where this engine still has such a region, it is named: a *spliced* body must be typed instructions only,
because it has no frame for a generic one to run on. That is the next thing to lift (section 10), and it is the
same lift as multi-frame deopt.

The ways into the graph are general in the same sense: the first instruction, a resumption, a handler are one
mechanism (`Dispatch`; a block entered from outside knows only its stack depth). An OSR entry at a loop head
would be a fourth of the same kind.

## 8. What was measured, and what was run

### The loops (`./python x/hirsteps.py <name>`; instructions of generated code a trip)

| loop | built-in tier | hir | |
| --- | --- | --- | --- |
| `sum_totals`: `s += x.total()` over dataclasses | 277, and 3 calls out | 196, none | the method's body in the loop, `s` a machine int |
| `count`: a `while` over two ints | 61 | 44 | |
| `sum_products`: `total += x * k` over floats | 113 | 114 | |
| `temps`: the same with two temporaries | 131 | 148 | 512 before a loop's own temporaries stayed numbers |

Parity on the plain numeric `for` loops, behind by a little where there are temporaries: the built-in tier's loop
carry is tight, and hir re-reads `k` out of its float every trip and stores the iterator back at every `FOR_ITER` -
both are the first passes to write (section 10).

### Real programs

`./python x/hirbench.py real` - each column a process of its own, each workload held to the interpreter's result;
ns a call, on a machine running the soaks at the time (so: the order of things, not the digits):

| program | interpreter | built-in tier | hir, hook | hir, no hook |
| --- | --- | --- | --- | --- |
| http_ping | 9.96 ms | 0.84x | 1.22x | 1.24x |
| marshal | 7.93 ms | 0.72x | 1.16x | 0.71x |
| json_stream | 10.07 ms | 0.86x | 1.10x | 0.79x |
| sql_render | 5.48 ms | 0.83x | 1.81x | 1.23x |

That table is from before the changes this section goes on to describe, and from a busy machine: it is here for
what it showed, and the one taken as the block ended is further down. What it showed is not in doubt, because
the instruction counts say it too. `./python x/hirreal.py sql_render`: 135 of its code objects are hir's, one the built-in tier's, and in steady
state nothing leaves to the interpreter - so it is not churn. `./python x/hirfoot.py sql_render`, one request
single-stepped:

| | built-in tier | hir, as first measured | ... with that tier's caches and known calls | ... and its call plans |
| --- | --- | --- | --- | --- |
| all instructions | 1,732,263 | 2,562,727 | 2,483,433 | 1,786,432 |
| in generated code | 292,925 | 293,262 | 307,319 | 331,887 |
| in libpython | 818,716 | 1,402,712 | 1,318,721 | 839,525 |
| in paal's runtime | 506,518 | 684,233 | 679,661 | 500,629 |

The generated code was the same size of work. The difference was what it calls: under hir the general call
(`paal_call_py`, `paal_rt_call_py`: 386 thousand instructions against 147), generic attribute lookup
(`_PyType_Lookup...`, `_PyObject_GenericGetAttrWithDict`, the dict lookups under them: some 330 thousand against
135), and the frames those calls push. An instruction hir does not type is lowered by the baseline lowering - and
was lowered *as the first tier lowers it*, with none of the optimizing tier's plans.

Those plans are, each of them, one instruction lowered on the frame with that instruction's stack effect - which
is all hir's embedding asks of a generic instruction. So they were handed over, in two steps:

- `codegen(plans_out=...)` stops before lowering and gives its plans away (`SitePlans`, `plan_sites` in
  `paal/hir/runtime/compiling.py`). First the single-instruction ones: attribute, class-value and method caches,
  stores, and a known call for *every* call of one function (the built-in tier plans those only where it does not
  splice). 2.56 -> 2.48 million: the general call path halved, the rest little changed.
- Then the call plans: a body spliced with its own scratch frame (calls and joins inside it and all), a record
  built in place, a C function or a builtin called directly, a property's getter, `super` lookups. hir's
  prologue allocates what they run in, as the built-in tier's does, and the planner's global cells serve every
  planned global read. **2.48 -> 1.79 million.** The profile of what is called is now the built-in tier's, line
  for line (`paal_rt_call_py` 112 thousand in both, `paal_call_py` 35, ...).

hir also splices more itself than it did: branching bodies, functions through globals (section 3). Where both
could splice a call, hir's own lift wins (the instruction is no longer generic); where hir cannot - a body that
calls, loops or joins - the built-in tier's splice is used as it is.

All four programs, one request each, as the block ends (`./python x/hirfoot.py <program> builtin hir`):

| program | built-in tier | hir | |
| --- | --- | --- | --- |
| sql_render | 1,732,263 | 1,786,432 | 1.03x |
| marshal | 516,162 | 546,942 | 1.06x |
| json_stream | 15,430,122 | 17,021,334 | 1.10x |
| http_ping | 991,351 | 1,138,647 | 1.15x |

Where http_ping's 147 thousand are, from the same output: 77 thousand more in libpython, 41 more in generated
code, 17 more in paal's runtime - `paal_rt_call_py` 42 thousand against 13, type lookups 28 against 20: calls
and attribute reads that the built-in tier planned and hir's embedding did not get, or got and declined
(`fused` pairs - a plan made for two instructions at once is not taken - are the first place I would look).

And by the clock, the same command as the table this section began with, as the block ends
(`./python x/hirbench.py real`, from a snapshot of 162a9fd; the soaks over - though while the two hir columns were
taken a six-process test run was going on the same 48 cores):

| program | interpreter | built-in tier | hir, hook | hir, no hook |
| --- | --- | --- | --- | --- |
| http_ping | 9.34 ms | 0.80x | 0.94x | 1.02x |
| marshal | 4.87 ms | 0.71x | 0.74x | 0.82x |
| json_stream | 6.25 ms | 0.80x | 0.85x | 0.90x |
| sql_render | 5.14 ms | 0.84x | 0.85x | 0.88x |

The order is the instruction counts' order: the built-in tier first, hir behind it by what the counts say, and
no hook behind that by the frames the interpreter still pushes for whatever has not been given its entry yet and
by generators' bodies. sql_render, where the counts are 1.03x apart, is 0.85x against 0.84x.

What that makes of the design: the embedded lowering is not a stopgap for unsupported opcodes, it is the
built-in optimizing tier's whole per-instruction repertoire, available under every instruction the graph does not
take; and the graph takes an instruction only when it can do better. Nothing is lost by moving a function to hir,
which was not true this morning.

What it does not make: a reason to stop lifting. The spliced bodies of the built-in tier are opaque to the graph
- nothing typed flows in or out of them, and a number crossing one is an object. That is section 10's item 3.

### What was run

`paal/hir/tests`: 102 tests, each `check()` in them the four-way comparison of the short version's item 7.
Two trees were run to the end: cfc27da (the engine before the call plans) and the block's last engine commit,
3fe811e (the call plans, and nothing else) - its suites and quick soaks on 3fe811e itself, its full soaks on
162a9fd, which differs only in a helper of the tests.

| what | command | cfc27da | the last tree |
| --- | --- | --- | --- |
| the whole tree, default engine | `pytest paal -n 12` | 3323 passed, 169 skipped, 8 xfailed | the same |
| black-box suite under hir | `pytest paal/tests --engine hir -n 12` | 429 passed, 231 skipped | the same |
| ... with no hook | `pytest paal/tests --engine hir --hookless -n 12` | 407 passed, 252 skipped, **1 failed** (below) | the same, the same test |
| the suite under hir, debug allocator | `PYTHONMALLOC=debug pytest paal/tests --engine hir -n 12` | | 428 passed, 231 skipped, 1 failed (the same test) |
| hir's tests, counts and debug allocator | `PYTHONMALLOC=debug pytest paal/hir/tests --hir-refs 4` (and `--hir-refs 8` without) | | 102 passed, each |
| quick soak under hir | `python -m paal.tools.soak --engine hir` | | 24 modules, 0 differing (1 known) |
| quick soak, no hook | `... --engine hir --hookless` | | 24 modules, 0 differing (1 known) |
| full soak under hir | `python -m paal.tools.soak --full --engine hir` | 111 modules, **1 differing** (2 known): the crash below | 111 modules, **0 differing** (2 known) |
| full soak, no hook | `... --full --engine hir --hookless` | 111 modules, 0 differing (2 known) | 111 modules, 0 differing (1 known) |
| soak, default engine | `python -m paal.tools.soak [--full]` | quick: 24 modules, 0 differing (1 known) | (full, on 9b60ced: 111 modules, 0 differing, 2 known) |
| lint | `make check` (flake8, ruff, mypy) | clean | clean |
| the C for the other platform | `-U__linux__ -fsyntax-only`, g++ and clang++ | clean | (no C changed) |
| arm64 | emulated aarch64 Linux, `paal/hir/tests` | 100 passed, 2 failed (below) | 102 passed (47 minutes) |

Earlier full soaks under hir, on 3a24520 and 94f6799: 111 modules, 0 differing each; with no hook, on 94f6799:
the same.

**arm64.** qemu-user and a cross-built 3.14.10t, as docs/72 - the recipe rebuilt, since scratch does not survive
a session. No run showed generated arm64 code computing a wrong result or dying. `paal/cpy paal/baseline`: 107
passed. `paal/tests` (on 36952c7, an hour and a half): 644 passed, 3 skipped, 9 failed - each read: real-time
limits that emulation thirty times slower cannot meet (the 30 s join at shutdown, the re-tier's one-second
compile budget, a 40 s loop), and their knock-ons in the same worker; the ones rerun with those limits stretched
pass. `paal/hir/tests` on cfc27da: the two failures are that same 30 s join, and a test whose worker was killed
after 18 minutes - it rebuilt its graph inside a low-threshold session, so the JIT compiled the lifter; it
passes alone, and the tests now build graphs with the JIT off on their thread (162a9fd). Not run: anything on the
M4, or on macOS at all; the bench suites other than `real` since the plans were shared.

**The test that fails.** `test_jit_threads_take_no_signals.py::
test_a_virtual_timer_never_fires_after_its_handler_disarmed_it`: in both suite runs with no hook, and once under
hir behind the hook (the run under the debug allocator, on a loaded machine) - each time `(round, 5, [4])`: a
fifth call of the handler began after the fourth had disarmed the timer. It is a test of timing, and it is not
one mode's: 24 copies at once, each alone in its process - the default engine failed one of 24, hir none, no
hook none; one at a time - no hook failed 1 of 12, the others none of 6. Both tiers make the check after a call
that the test is about (`_post_call_monitoring_check`; hir's prologue sets up what it needs), so I do not know
what lets a pending expiry past the disarming call's return. It is not in a skip list: it should keep failing
until someone knows.

The soak earned its place three times before that: the functions waiting for the entry held strongly (section 6,
`test_list`, `test_tuple`, `test_scope`); the compile thread's swap check made outside the loop's guard against no
memory; and `test_bytes` / `test_str` under no hook, which turned out to be CPython's instrumentation allocating
at a function's first call (CAVEATS.md, and the soak makes the one call its harness depends on beforehand).

The built-in suite's tests that are about the built-in engine's own workings - its metadata, its plans, its tier
names - are listed in `paal/hir/tests/builtin_suite_skips.txt`, made from runs in which every failure was read by
its failing statement: all on an assertion about those workings, none on what the program computed. Where such a
test's helper only *waited* for the built-in tier's name, the helper now waits for the installed engine's code
instead, and the test runs: the generator tests, and 49 of the 63 tests of the two unboxed-locals files, which
are exactly the behaviour this engine's pending locals have to match. What an engine with no hook cannot pass, by
what the mode is, is in `hookless_suite_skips.txt` with the reason for each group.

### One crash

The full soak under hir on cfc27da: `test.test_dynamic: plain: ran; under the JIT: exit status -11`. What the
process left:

```
Fatal Python error: Segmentation fault
Stack (most recent call first):
  File ".../unittest/loader.py", line 221 in shouldIncludeMethod
  File ".../unittest/loader.py", line 231 in getTestCaseNames
  File ".../unittest/loader.py", line 94 in loadTestsFromTestCase
  File ".../unittest/loader.py", line 111 in loadTestsFromModule
  File ".../unittest/loader.py", line 178 in loadTestsFromName
  File ".../paal/tools/soak.py", line 244 in _run_rounds
Current thread's C stack trace (most recent call first):
```

and nothing after that last line. So: the main thread, in the loader's little closure that asks whether a name
starts with `test` - one of the hottest functions of every soak run, compiled in every one - at the start of some
round. Line 221 is where the frame's instruction pointer was last written, not necessarily where the fault was.

The empty C stack says more than it seems to. Tried in this build (`python -X faulthandler -c ...` with ctypes):
a bad *load* in C prints the whole C stack; a fault at a mapped address with no unwind tables - which is what a
bad load in generated code would be - prints three frames and then `Binary file '<unknown>' [the address]`; and a
call to an address that is *not mapped* prints the header and nothing, because `backtrace()` dies reading at the
program counter. This is the third. So it was not a guard reading a dead object: control went somewhere that does
not exist - a call through a pointer that was null or garbage (in C or in generated code), or a return to a
clobbered address.

What was done about it:

- **Rerun.** The module's JIT run, the full soak's settings, many at once: 12 on cfc27da; under gdb on the last
  tree 26, 56 and 56 at once, then 13 batches of 14 while the last soaks ran. 332 runs; none died.
  `./python x/soakrerun.py test.test_dynamic` is that, kept: a run that dies leaves gdb's account of it.
  **Then on cfc27da again, under gdb: 90 clean; in the next 52 one died; and of 336 more, with the frame and the
  generated code dumped at the fault, two** (below). On that tree, then: 3 of 490.
- **The function, in the harness.** The loader's closure, as written, held to the interpreter with a profile that
  only ever saw the early return and with one that saw everything: every one of its 39 leaving sites and 5 side
  paths forced. It passes.
- **With CPython's debug allocator** (`PYTHONMALLOC=debug` - `mimalloc_debug` in this build - under which a
  freed object reads as a pattern, so that calling through one faults there and then): 14 more runs under gdb,
  none died. The engine's own tests (every forced path) and the black-box suite under hir, the same way: 102
  passed; 428 passed, and the timer test above failed.
- **Reference counts, on every forced path.** `check()` compares the outcome of single calls, and a reference
  given up twice does not show in one call - the object is usually still there. It can now hold each argument's
  count, over N calls, to what the interpreter leaves it at: on the compiled code, on each forced leaving site and
  side path, and on the observed compile (`pytest paal/hir/tests --hir-refs 8`). 102 passed; and the loader's
  closure the same way with names that are not interned - the names `dir()` gives for an ordinary class are
  all immortal in this build (111 of 111 for a `TestCase`), which hides a lost reference from every other run
  of that function here, the crashed one included. (It watches the arguments, not what a
  function makes for itself.)
- **Read**, for what could leave generated code holding something dead: what replaces a running function's code
  (retired with its metadata until the code object dies - `rt.cc`, at attach); what the handed-over plans bake by
  address (`SitePlans.keepalive`, kept in the metadata); the graph's own pins behind `GuardIs` and
  `GuardFunction`; the inline close in typed code and its cold path; the scratch the prologue allocates against
  what the built-in tier's does; whose globals a spliced body's guard compares; every read of a code state's
  entry against the places that clear it (all check for null). Nothing found.

What was known before it was caught: it is rare - one module-run in the 444 of the four full soaks under hir
(the last tree's among them, clean), none in the 333 with no hook. If it came in with a change, the change is one
of two: between the last clean full soak under hir (94f6799) and this one the engine gained the built-in tier's caches and a known call at
*every* call of one function (c8a5661 - the built-in tier itself plans a known call only where it does not
splice, so that lowering now runs at sites it never did), and the monitoring check in `GuardFunction` (cfc27da,
which only loads). What is not known is everything else, including whether it is this engine's at all - the
default engine's last full soak was earlier in the block (9b60ced) and clean.

**What the ones caught under gdb show** (cfc27da; the last half hour of the block). The first:

```
Thread 1 "python" received signal SIGSEGV, Segmentation fault.
#0  0x0000000000000098 in ?? ()
#1  PyObject_GetAttr (v=0x7d057b132818, name=0x7d057b6cbe88 <_PyRuntime+53864>) at Objects/object.c:1303
#2  paal_getattr (tstate=<optimized out>, frame=0x7d057b132810, owner=<optimized out>, oparg=<optimized out>)
        at paal/_rt/helpers.cc:1213
#3  0x00007d0579462eca in ?? ()                 <- generated code
```

- It is the wild call the empty C stack said it was: `PyObject_GetAttr` calling a `tp_getattro` of `0x98`.
- The receiver `v` is `frame + 8`: not an object - an address inside the `_PyInterpreterFrame` the code is
  running on. `Py_TYPE` of that is the frame's `f_builtins`, and 144 bytes into a dict is not a function pointer.

The second, with more dumped (the frame's words and the generated code, as `x/soakrerun.py` now does): the same three
frames, `v` again `frame + 8`, the name `testNamePatterns` - so the read is `self.testNamePatterns`, the last
line of the loader's closure, which has the built-in tier's **class-value plan** under it (c8a5661). The frame:
its locals in order (`testFunc` bound - the call had got that far), the stack pointer at depth 1, and the one
stack slot holding `frame + 8`. And the generated code up to the call:

```
lea    0x80(%r12),%rax        ; r12 is the frame
mov    %rax,0x40(%r12)        ; frame->stackpointer = depth 1
lea    0xcc(%r14),%rax
mov    %rax,0x38(%r12)        ; frame->instr_ptr = this LOAD_ATTR (offset 204)
mov    $0xc,%ecx              ; oparg
mov    %r12,%rsi              ; frame
mov    %r15,%rdi              ; tstate
movabs $paal_getattr,%rax
call   *%rax                  ; ... and %rdx, the receiver, is whatever it was
```

That block is the plan's miss branch - the generic read. It does not load the receiver itself, and I first took
that for the fault; it is not: the plan's guard, which dominates it, loaded the slot into `%rdx`, and the value
is simply still there. The frame's words say the same - the slot in memory holds `frame + 8` (so, in that
dump, does the slot four above it, one past anything the bytecode's stack reaches) - and so does the third
crash, where no register is involved at all:

```
#6  _PyObject_MakeTpCall (callable=0x71d4bf9f7818, nargs=1, ...)        <- frame + 8 again
#7  paal_call (oparg=1, slots=0x71d4bf9f7888, ...) at paal/_rt/helpers.cc:1744
```

`paal_call` reads its window from the frame; `slots` is slot 0; the callable it found there is `frame + 8`, and
it died formatting "'%.200s' object is not callable" from that "object"'s type.

So, what is established: the same closure (`shouldIncludeMethod`: five locals, so slot 0 is at `frame + 0x78`),
the same slot, the same value, at two different instructions - a read whose receiver `LOAD_DEREF` had just
pushed, a call whose callable a `LOAD_GLOBAL` or a typed method read had just pushed. Not established: where
`frame + 8` comes from. It is not a stack reference anything should make; it is the address of the frame's
`previous` field, or - the caller's frame ends exactly where this one begins - what a stack pointer of the
caller's would be two slots past the caller's end. Three things could put it there: generated code storing a
computed address where it meant a value (the lowering, or the register allocator handing a store the wrong
register); a slot the graph believes it holds (`_held`) that this path never wrote, showing what an earlier
frame left - though a leftover would not be the same value three times; or something outside the function
writing into the frame.

What I would do first, in this order: (1) on cfc27da, in gdb, at a crash: disassemble the whole function
(`x/2000i` from its entry; the code object's state has it) and find every store to `0x78(%r12)` and every
`lea 0x8(%r12)` - there are few; (2) a hardware watchpoint on that slot's address in a run that will crash is
not available in advance, but the same thing can be had by making the lowering check, in a debug compile, that
what it stores to a stack slot is not within the frame; (3) the IR of that function before and after
`cpy.passes.forward_frame_slots`, and pyqbe's output against C qbe's on it.
`./python x/soakrerun.py test.test_dynamic --batches 20` on cfc27da reproduces it about once in 160 runs, and
now dumps the frame and the code around the call. (A tree of cfc27da: `git worktree add --detach <dir> cfc27da`,
copy `paal/_rt.*.so` into its `paal/` - no C has changed since - and run the tool from there.) gdb's output
for the three crashes, whole, is in `x/hircrash/`.

I have not concluded that it is rare enough to live with, and you should not. It is the first item of
section 10.

## 9. Your questions

**"Can we intrinsify `super`? Transform it to a 2-arg form?"** It already is one, where it matters. In 3.14 the
compiler turns `super().name` and `super().name(...)` inside a method into `LOAD_GLOBAL super; LOAD_DEREF
__class__; LOAD_FAST self; LOAD_SUPER_ATTR`: the class and the instance are pushed explicitly, and
`LOAD_SUPER_ATTR`, when the global is the builtin, calls `_PySuper_Lookup(class, self, name)`. No frame is
consulted; `super_init_without_args` is reached only by a `super()` that is *not* followed by an attribute
(`s = super()`), or when `super` is shadowed. The built-in engine already resolves the common form to the pinned
method (`paal/tests/test_super_attr.py`). In hir it is a generic instruction today. Typed, it is the method plan with
a starting class: guard the global, take the class from the function's own `__class__` cell (a constant given
the function, which `GuardFunction` vouches for), guard the instance's type, walk the MRO at compile time - a
function and a receiver, ready to splice. The bare `super()` in a spliced body is then exactly your rewrite:
`super(<that cell's class>, <local 0>)`, both of which the graph has as values.

**"Is there a similar trick for `globals`?"** Yes, and it is simpler. `globals()` is `PyEval_GetGlobals()`: the
current frame's `f_globals`. In a function compiled on its own frame it just works. In a spliced body there is
no callee frame and the builtin would answer with the *caller's* globals - but the callee is a known function
(guarded), and a function's `__globals__` cannot be reassigned: so `globals()` there is a constant, that dict,
behind the guard that `globals` is still the builtin. The same constant is what a spliced body's own
`LOAD_GLOBAL`s read through. What has no such trick: `locals()`, `vars()` and `dir()` with no argument, `eval`
and `exec` with no dicts, `sys._getframe`, `inspect.currentframe`. Called by their own names they are visible to
the lifter, and a body that calls one is not spliced. Called through an alias they are a call of something
unknown - which no spliced body may contain until it can be given a frame.

**The NULL stack pointer**: section 4.

**"stw in watchers is fine, but can even this be configurable?"** Yes. Nothing in this block uses watchers:
every assumption is a guard, re-checked where Python may have run. The design that would use them, and where the
knob goes:

- A compiled unit gets one invalidation word. An assumption is (the watched object, that word). A type watcher,
  a function watcher (`MODIFY_CODE`, `MODIFY_DEFAULTS`), a dict watcher for globals set the words of what
  depends on the thing changing.
- Compiled code polls its word where it already asks after the frame - after each instruction that can run
  Python, and on back-edges - and leaves if set.
- **With the knob on**, the watcher callback stops the world before setting the words. A type watcher fires
  under the type lock *before* the change and with no stop-the-world of its own; stopping there means every
  other thread is at a safepoint - a poll - when the change lands, so no thread is mid-stretch on a stale
  assumption. That is strictly sound, and it makes a class change in a hot program cost a stop-the-world.
  (Function changes already stop the world themselves, after their watcher fires.)
- **With the knob off**, the words are set without stopping: a thread already past its poll finishes its
  guard-free stretch on the old assumption. That is the race described in section 3, stretched from "a guard and
  its load" to "from one call to the next". It is what the built-in engine's bodies do today.

What watchers would buy here, measured against the guards they replace: `GuardFunction` goes entirely (a load
and a compare per spliced call), `GuardType` becomes a pointer compare; `GuardUnshadowed` stays (an instance
gaining an attribute is no type event). The larger prize is globals as constants, which is what makes a plain
function call spliceable - the built-in engine's watched cells (docs/55) are the mechanism, and hir's generic
`LOAD_GLOBAL` already reads through its unwatched ones.

**Async.** Under the hook it is compiled now (section 5). Under no hook it is the interpreter's until the
generator types' slots are wrapped (section 6). Neither is a redesign.

**Known-safe C callees, and CPython's internals in line.** The pieces are the ones this needs: an op is a few
lines in `ir/ops.py` and a few in the lowering, with layout constants from `_rt`; `LoadField` is
`LOAD_ATTR_INSTANCE_VALUE` written out, atomics included, and `SrCloseFast` half of `_Py_DecRefShared`.
`len(a_list)` as a relaxed load of `ob_size` is a `GuardType` on the receiver, a guard that `len` is the
builtin, and a load. None of hir's own is in yet - the first to add are `len`, `isinstance` against a class, and
list and tuple subscripts with a machine-int index. (What the built-in tier already calls directly - its C-method
and builtin plans - hir's code now calls the same way, through the shared plans of section 8; those results are
objects, not numbers the graph can use.)

**Out of memory while leaving**: `Py_FatalError`, as agreed.

## 10. Not done, in the order I would do it

0. *(Done: docs/75.)* **Fix the crash** (section 8, "One crash"): a stack slot of the loader's closure holding `frame + 8`. It
   reproduces on cfc27da about once in 160 runs of `./python x/soakrerun.py test.test_dynamic`; the section says
   what is established, what is not, and what to look at first. Nothing else in this list matters before it.
1. **The rest of the gap on real programs** (section 8): 3 to 15 per cent more instructions than the built-in
   tier, in calls and attribute reads. `x/hirfoot.py <program> builtin hir` names the C functions; the plans
   declined because they span two instructions (`SitePlans.fused`) are where I would look first. And the timings
   of the other suites (`x/hirbench.py glue`, `glue2`, `game`, `numeric`), which were not retaken after the plans
   were shared.
2. **Passes.** There are none; the lifter does what is done. The obvious first ones: hoist a loop-invariant
   unbox (`sum_products` re-reads `k` out of its float every trip); keep the loop's iterator in its slot rather
   than storing it again at every `FOR_ITER`; drop a `GuardType` that an earlier one in the same stretch
   dominates when they come through different values of the same object.
3. **A spliced body with a join, a loop, a call.** Branching bodies are in (section 3); ways that meet again need
   the lifter's own join machinery run on the body's blocks. A call, or any generic instruction, in a body needs
   more: the body's frame state as a second frame under the caller's, and the helper that makes that frame real
   when something in the body leaves or needs one. With it "pure" stops being a requirement.
4. **Globals in a spliced body.** A function called through a global is spliced (section 3), but a body that
   itself reads a global is not: it has no frame for the generic `LOAD_GLOBAL` to run on. The callee's globals
   dict is a constant given the function; the read is then the built-in tier's cell with that dict.
5. **A machine int wider than compact.** `int_loop` in the numeric suite sums past 2^30 and leaves; a 64-bit
   representation with overflow guards is the fix.
6. **Profiles that outlive the first tier.** Once hir's code is attached nothing records; a site the first tier
   never ran stays generic. The interpreter's own caches after a leave are the source (docs/70); in the
   free-threaded build a type's version cannot be turned back into the type without a registry, which the
   running code has to feed.
7. Watchers with the knob; the generator slots under no hook; the closure policy; uninstall's restore.
8. **Leaving is in-line code.** Each guard's way out is a block of its own that rebuilds the frame; a function
   with many guards is large (the figures in section 8 are for hot paths, not sizes). A table and one helper,
   as docs/73 has it.

## 11. Things that were wrong on the way

- `test_objects.py`'s class-mutation tests shared code objects across tests in one process: a profile went
  polymorphic by the fourth test, legitimately, and the fifth failed under load only. Fresh code per test.
- The hookless tests assumed every compiled function gets the entry. One whose caller is compiled never does, and
  need not.
- I measured loops for five hours and programs in the sixth. The loops said the engine was ahead; the programs
  said it was slower than the interpreter, and one single-stepped request said why in two minutes. `x/hirfoot.py`
  and `x/hirbench.py real` are the first things to run after any change to this engine, not the last.
- I took "leave to the interpreter" for raise and for handlers to be free. It is correct and it counts: 64 of
  them and the function is the other tier's. That is how the frame-object problem of section 4 showed itself.
- The first hookless version kept the functions waiting for the entry alive (section 6). No test of mine would
  have found it; CPython's did, on the first soak.
- A suite test takes monitoring tool id 5 for itself before installing. With no hook `install()` then failed half
  way - the runtime installed, the monitoring not - and the test's own clean-up never ran, which took every later
  test in that process with it. `install()` now leaves nothing behind when it fails.
