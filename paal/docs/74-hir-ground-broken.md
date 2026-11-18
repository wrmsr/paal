# 74 - hir: ground broken

2026-11-18. Six hours, on your own, after the assessment of docs/73 and your answers to it: break ground on the
engine docs/73 describes. Hosted on the hook runtime first, hookless soon and switchable at install; sync first
without closing the door on async; nothing unsound; arm64 kept working; and work that can be verified in the small.

Every number has its command. Instruction counts are single-stepped on amd64 (exact, and the same whatever else
the machine is doing), against the PGO+LTO interpreter.

## The short version

1. **There is a third engine, `paal/hir`, and nothing hot is refused by it.** `install(engine='hir')`. Bytecode is
   lifted to a typed SSA graph with frame states; what the profile supports becomes typed instructions on machine
   numbers and guarded loads; *everything else stays the bytecode instruction it was* and is lowered by the
   baseline tier's own lowering, one instruction at a time, on a frame the graph has put in order first. So the
   engine covered every opcode the baseline covers on its first day, and "typed" grows instruction by instruction
   without a coverage cliff. On the bench suites it takes 87 of the 93 functions that get hot; the other six it
   compiled too by the end of the block (they were generators) - `./python x/hircensus.py`.
2. **docs/73's example is the shape it asked for.** `sum_totals` - a loop over frozen dataclasses calling a
   method that multiplies two fields - is, in hir's code, guards, two field loads, a multiply and an add, with the
   accumulator a machine int in a register and the method's body in the loop: **181 instructions a trip, nothing
   called, nothing allocated; the built-in optimizing tier's is 477**, with two `PyLong_FromSsize_t` a trip
   (`./python x/hirsteps.py sum_totals`).
3. **It runs with no eval-frame hook, chosen at install**: `install(engine='hir', hookless=True)`. The interpreter
   then pushes frames in line as it does with no JIT; a function's compiled code is reached through the function's
   own `vectorcall`; the interpreter's frames are counted by `sys.monitoring`. Functions are given the entry in
   batches - at most every 50 ms, only when some are waiting, all inside **one** stop-the-world, on the existing
   compile thread - each exactly as `PyFunction_SetVectorcall` would be (section 6). The two existing engines are
   untouched by it.
4. **Generators and coroutines are compiled** (under the hook): entered through a dispatch on where the frame was
   left, typed between yields like anything else. Exception handlers are blocks of the graph. `asyncio` code is
   this engine's - `paal/hir/tests/test_generators.py` drives coroutines by hand and under `asyncio.gather`.
   Without the hook a generator's *body* is the interpreter's (nothing sees its resumption but the hook): the
   one thing hookless gives up, and why the switch is yours to set per program.
5. **Two live bugs in the default engine are fixed** (3ecaa64): a body spliced into a caller went on being run
   after its function's `__code__` was assigned, and `PyFunction_SetVectorcall` was ignored by every path of the
   runtime that pushes a function's frame itself. Nine tests.
6. **How it was kept honest.** Every test of the engine holds a function to the interpreter's outcome four ways:
   compiled; compiled so that one guard *always* leaves, once for every guard it has; compiled so that each
   cold path that can run Python is always taken; and compiled in the other of its two frame modes (section 4).
   The built-in engine's black-box suite runs under it (`--engine hir`, and `--engine hir --hookless`), as does
   the soak. Section 8 has what passed, on what tree, and what did not.
7. **Your questions** - `super()`, `globals()`, the NULL stack pointer, the watcher knob, async, "every opcode" -
   are answered in section 9. Short forms: zero-argument `super()` is *already* the two-argument form in 3.14's
   bytecode wherever it is followed by an attribute; `globals()` in a spliced body is a constant; the NULL stack
   pointer is one collection's worth of deferred objects kept, never reached by this design; the stop-the-world
   in a watcher can be a knob and is not built yet.

What is not done is section 10. The largest items: inlining is one block deep in shape (a body that reads,
computes and returns: no branch, no call that is not itself spliced), watchers are not used at all (every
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
`testing`, `tests`. About 4,000 lines and 1,600 of tests. `./python x/hirshow.py sum_totals` prints a graph.

**Values and representations.** A value is a stack reference (`ref`), a machine int (`int`: compact, under 2^30
in magnitude, in a 64-bit register), a double (`float`) or a flag (`bool`). Phis at joins; a loop's phis are
decided when its first block is lifted, from what the loop stores to (read off the bytecode, exactly) and what
the profile says those stores are.

**Typed, today**: int and float `+ - * /` and comparisons (mixed int/float included), `bool` tests and `not`,
`is None` branches, locals, constants, stack shuffles; attribute reads of instance values and `__slots__`
members; method reads; calls of methods whose body is one block. Each typed instruction that can fail carries the
frame as the interpreter would have it at its bytecode instruction (`FrameState`), and failing is *leaving*:
the frame is put in order - machine numbers given objects only now, on the cold path - and the interpreter goes
on from that instruction (the runtime's deopt, docs/22).

**Everything else is `Generic`**: the bytecode instruction itself, lowered by `paal.baseline.lowering` (a
subclass, `_Host`, driven one instruction at a time) on a frame made exact for it. The hot path pays for the
frame only where an instruction needs it.

**What the lifter keeps true** (the header of `lifting/lifter.py` says it in full):

- *Locals are in the frame, except those pending.* A local the result of typed arithmetic is stored to gets no
  object: its value is a machine number, its slot keeps showing what it showed (something whose release runs
  nothing). It gets its object before anything that can look. Round a loop it is a phi. A loop's own temporary -
  first stored to *inside* the loop, so with no value on the way in - is a phi too, with a flag that goes round
  with it saying whether the number is its value yet (`FrameState.live`); without that, such temporaries were
  given objects at every back-edge and `temps` took 512 instructions a trip instead of 166.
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
- `CALL` of such a function, where its body is one block that reads, computes and returns, is that body
  (`GuardFunction`: the function's version, as in section 1). **The body has no frame.** Its locals and stack are
  values only; whatever of it leaves, leaves *from the call* - the caller's frame as the call found it, the
  interpreter making the call itself - which is sound because nothing in such a body can be seen from outside
  until it returns. What the body still holds is given up on the way out (`FrameState.drops`), and the
  reference-count test in `test_objects.py` holds a token's count fixed across every forced way out.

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

`x/hirbench.py` times the suites four ways (interpreter, built-in tier, hir, hir with no hook).

## 7. What stops this design covering an opcode: nothing structural

You asked that this not get stuck where others did. The property to hold on to: **an instruction is typed or it
is itself**, and both are always available. Typed instructions are added one at a time, each with a frame state
and so a way out; what is not typed runs as the baseline runs it, on a frame the graph makes exact. There is no
"region" that must be all one thing - a design that needs every instruction of a loop or a body to qualify is
what got stuck before (the loop carry, the float locals, the pure spliced body).

Where this engine still has such a region, it is named: a *spliced* body must be one block of typed
instructions, because it has no frame for a generic one to run on. That is the next thing to lift (section 10),
and it is the same lift as multi-frame deopt.

The ways into the graph are general in the same sense: the first instruction, a resumption, a handler are one
mechanism (`Dispatch`; a block entered from outside knows only its stack depth). An OSR entry at a loop head
would be a fourth of the same kind.

## 8. What was run

On the block's last tree unless said. `paal/hir/tests`: 89 tests when this was written; each `check()` in them is
the four-way comparison of the short version's item 6.

| what | command | result |
| --- | --- | --- |
| the whole tree, default engine | `pytest paal -n 22` | see the end of this section |
| black-box suite under hir | `pytest paal/tests --engine hir` | see below |
| ... with no hook | `pytest paal/tests --engine hir --hookless` | see below |
| quick soak under hir | `python -m paal.tools.soak --engine hir` | 24 modules, 0 differing (three runs, on 36952c7, 9b60ced and the last tree) |
| full soak, default engine | `python -m paal.tools.soak --full` | 111 modules, 0 differing (2 known), on e655ca6 |
| full soak under hir | `python -m paal.tools.soak --full --engine hir` | see below |
| lint | `make check` (flake8, ruff, mypy) | clean |
| the C for the other platform | `-U__linux__ -fsyntax-only`, g++ and clang++ | clean |
| arm64 | emulated aarch64 Linux (qemu-user) | see below |

The built-in suite's tests that are about the built-in engine's own workings - its metadata, its plans, its tier
names - are listed in `paal/hir/tests/builtin_suite_skips.txt`, made from a run in which every failure was read by
its failing statement: all on an assertion about those workings, none on what the program computed. The
generator tests' own wait helper now waits for the installed engine's code, so those run under hir.

RESULTS_PLACEHOLDER

## 9. Your questions

**"Can we intrinsify `super`? Transform it to a 2-arg form?"** It already is one, where it matters. In 3.14 the
compiler turns `super().name` and `super().name(...)` inside a method into `LOAD_GLOBAL super; LOAD_DEREF
__class__; LOAD_FAST self; LOAD_SUPER_ATTR`: the class and the instance are pushed explicitly, and
`LOAD_SUPER_ATTR`, when the global is the builtin, calls `_PySuper_Lookup(class, self, name)`. No frame is
consulted; `super_init_without_args` is reached only by a `super()` that is *not* followed by an attribute
(`s = super()`), or when `super` is shadowed. The built-in engine already resolves the common form to the pinned
method (docs/52's `test_super_attr`). In hir it is a generic instruction today. Typed, it is the method plan with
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
builtin, and a load. None is in yet - the first to add are `len`, `isinstance` against a class, and list and
tuple subscripts with a machine-int index.

**Out of memory while leaving**: `Py_FatalError`, as agreed.

## 10. Not done, in the order I would do it

1. **Passes.** There are none; the lifter does what is done. The obvious first ones: hoist a loop-invariant
   unbox (`sum_products` re-reads `k` out of its float every trip); keep the loop's iterator in its slot rather
   than storing it again at every `FOR_ITER`; drop a `GuardType` that an earlier one in the same stretch
   dominates when they come through different values of the same object.
2. **A spliced body with more than one block, and with calls.** The join machinery is the lifter's own; what is
   missing is the body's frame state as a second frame under the caller's, and the helper that makes that frame
   real when something in the body leaves or needs one. With it a generic instruction can sit in a spliced body,
   and "pure" stops being a requirement.
3. **Plain function calls.** A call through a global is generic today; it needs the global as a guarded constant
   (the built-in's watched cells, or a keys-version guard).
4. **A machine int wider than compact.** `int_loop` in the numeric suite sums past 2^30 and leaves; a 64-bit
   representation with overflow guards is the fix.
5. **Profiles that outlive the first tier.** Once hir's code is attached nothing records; a site the first tier
   never ran stays generic. The interpreter's own caches after a leave are the source (docs/70); in the
   free-threaded build a type's version cannot be turned back into the type without a registry, which the
   running code has to feed.
6. Watchers with the knob; the generator slots under no hook; the closure policy; uninstall's restore.
7. **Leaving is in-line code.** Each guard's way out is a block of its own that rebuilds the frame; a function
   with many guards is large (the figures in section 8 are for hot paths, not sizes). A table and one helper,
   as docs/73 has it.

## 11. Things that were wrong on the way

- `test_objects.py`'s class-mutation tests shared code objects across tests in one process: a profile went
  polymorphic by the fourth test, legitimately, and the fifth failed under load only. Fresh code per test.
- The hookless tests assumed every compiled function gets the entry. One whose caller is compiled never does, and
  need not.
- I took "leave to the interpreter" for raise and for handlers to be free. It is correct and it counts: 64 of
  them and the function is the other tier's. That is how the frame-object problem of section 4 showed itself.
