# 76 - hir: the gap to the built-in tier closed, a first pass, more bodies; and what an asyncio workload says

> **Read docs/77 with this.** Section 10 ("Next") is superseded there; so is the conclusion of section 4 that
> bodies with loops and calls "need cheap real frames" (the purity wall is hir standing on baseline's lowering, not
> a want of frames), and the rule of section 7 (what the compiler may ask of the program's objects) is withdrawn
> with the isolation of docs/75 - the `classmethod`-subclass fix it led to stays.

2026-11-18, the rest of the nine-hour block whose first part is docs/75 (the crash). Your four points, in your
order: the crash (docs/75); the 3-15% gap on real programs; graph passes; spliced bodies with joins, loops and
calls. Then "hotspot-style performance in the large", which I took to a workload shaped like what you run.

Instruction counts are single-stepped on amd64 against the PGO+LTO interpreter and do not move with load. Timings
were taken on a quiet machine and say so. Every number has its command.

## The short version

1. **The gap to the built-in tier on real programs is 0-3%, from 3-15%.** One request of each, hir's instructions
   over the built-in optimizing tier's (`./python x/hirdiff.py <program>`):

   | | at the start | now |
   | --- | --- | --- |
   | http_ping | 1.148x | 1.029x |
   | marshal | 1.063x | 1.003x |
   | json_stream | 1.073x (first taken after the first two changes) | 1.017x |
   | sql_render | 1.025x | 1.004x |

   Three things that were plans the built-in tier already had and hir was not using - its watched global cells,
   its method cache for a read fused with the `PUSH_NULL` after it, its operator fast paths - and one of hir's
   own: a global that is a definition, read as a constant behind a guard. Section 1.
2. **In time, hir is within a point of the built-in tier on all four.** `./python x/hirbench.py real`, quiet
   machine, against the interpreter: hir behind the hook 0.72-0.82x (it was 0.74-0.94x at the end of docs/74),
   the built-in tier 0.71-0.82x, hir with no hook 0.76-0.93x (0.82-1.02x). Section 2.
3. **There is a first graph pass**, and it is small: an unbox of a value made before a loop is made once, before
   the loop. `total += x * k` over floats: 113 instructions of generated code a trip to 107.8. Section 3.
4. **Spliced bodies: ways may meet again; a body may read globals; a call spliced inside a body no longer turns
   the body down** (that last was a bug). It moved the count of bodies spliced very little - 33 to 37 on
   http_ping, 9 to 16 on sql_render - because each attempt now stops at the next impure thing instead. Loops and
   calls that are not themselves bodies are not done, and I do not think they should be done as "more purity":
   section 4.
5. **On an asyncio workload the JIT is no faster than the interpreter - any tier, any engine - and for its first
   150 runs it is twice as slow.** `./python x/asyncbench.py`, settled, quiet machine: the interpreter 1.18 ms,
   the built-in tier 1.18 ms (1.00x), hir 1.23 ms (1.04x), hir with no hook 1.32 ms (1.12x). The instructions are
   4% fewer than the interpreter's; a fifth of them are the runtime's frame and generator entry. This is the
   thing I would have you read: section 5.
6. **Three soundness fixes found on the way, one of them older than this session.** The built-in tier planned
   *anything that is a* `classmethod` read off a class as one: a subclass with a `__get__` of its own - the
   `classproperty` recipe - raised `TypeError` under the JIT where the interpreter returned the result. And two
   of my own making, caught the same hour by the isolation test of docs/75: the graph printer called `repr()`
   on a program's object at every compile, and the lifter asked `isinstance` of one. Section 7.
7. **Two things about measuring**, both of which cost me time: 5-8% of every request, under the interpreter and
   under the JIT alike, is `__tls_get_addr` - this CPython is an `--enable-shared` build, and that is what a
   thread-local costs from a shared library; and the single-step tool forks, so what the compile threads had
   queued to free was freed inside the measured request, once, as half a million instructions. Section 6.

## 1. The gap on real programs

docs/74 left hir at 1.03-1.15x the built-in tier's instructions on the four programs and guessed at "calls and
attribute reads the embedding does not get". `x/hirdiff.py` (new) steps one request under each and prints the
difference by function, in generated code and in the C it calls. What it showed, in the order found:

**Globals.** Every `LOAD_GLOBAL` hir left as a bytecode instruction read through the *first* tier's cell: the
dicts' keys versions compared, some thirty instructions. The built-in tier's own compile is told the one pair of
dicts the code runs with and each read's form, checks the pair once at entry, and reads each global as one load
of a word the runtime's dict watcher keeps (docs/55). hir's planner call simply was not passing the dicts. Now it
does; `SitePlans.watch_dicts`; hir makes the check at entry - a frame of the same code under other dicts is the
interpreter's from its first instruction, nothing having run. Not for a function that is resumed (a generator's
frame comes back in at the same entry, part way through). marshal 1.054x to 1.036x on this alone.

**Method reads the compiler emits in the plain form.** `check.state(x)` where `check` is bound by an import in
the module compiles to `LOAD_ATTR state` (plain, making a bound method) then `PUSH_NULL`, not the method form.
The built-in planner has a method cache for exactly this that does both instructions' work - it pushes the
function and the instance - and marks the pair "fused". hir lifted the two instructions separately and so
declined the plan: a bound method made and destroyed at each such call, and then the *call's* inline plan, which
guards for the function, missed and called through the runtime. 51 such sites in http_ping's hot code;
`paal_rt_call_py` was 12,632 instructions a request under the built-in tier and 41,615 under hir. The lifter now
takes the pair as one generic instruction with two results (`Graph.fused`), and where Python ran in it the
interpreter goes on *past* the `PUSH_NULL`. http_ping 1.128x to 1.043x.

**Operators.** A compare of two strs, a truth test of a bool or None, a subscript of a tuple or list by an int:
the built-in tier's `specialize` plans, for the instructions hir does not type itself. json_stream was calling
`PyObject_RichCompare` 263,000 instructions a request more than the built-in tier; now it is level in C.

**Definitions as constants.** The last step is hir's own, and it is where the engine's shape starts to pay:
in code compiled for its dicts, the function's own `LOAD_GLOBAL` of a function, a class, a builtin or a module
is no instruction on the frame at all. A guard - one load of the name's watched word, one comparison - and then
the object itself as a constant of the graph (`GuardGlobal`, the same guard section 4's bodies use). Nothing
stored to the stack and read back, no check after it, nothing known of the frame forgotten; and the lifter now
*knows* what `isinstance` or `Shape` is. A name rebound, shadowed or deleted empties the word first and the
interpreter reads it. Only definitions: a global the program keeps assigning would leave at every read, and
stays the instruction it was. marshal 1.029x to 1.003x, sql_render 1.013x to 1.004x, http_ping 1.039x to 1.029x,
json_stream 1.031x to 1.017x.

**What is left** is mostly in generated code: +3% to +13% more instructions in hir's code than in the built-in
tier's for the same functions (json_stream: 4.28M against 3.80M), spread evenly. It is the cost of the scheme
docs/74 chose - a generic instruction runs on a frame put in order first, and its results are read back from the
frame - against a tier that keeps operands in registers across instructions. One piece of it has a name:
every generic instruction that can run Python is followed by a check that nothing took a frame object, and a
cached attribute read, which runs no Python on its hit path, still pays it. The other piece on http_ping is
exceptions (`unicode_from_format`, `PyTraceBack_Here`: +10,000 a request): a raise in hir's code is the
interpreter's to handle, where the built-in tier elides some entirely.

I also typed `IS_OP` and the jumps on True and False (they were generic: 385 such jumps and 45 `IS_OP`s in
http_ping's compiled code, by `x/hirgeneric.py`).
Correct, simpler graphs, and **no measurable change** in any program's count. Recorded because I expected one.

## 2. Timings

`./python x/hirbench.py real`, from a snapshot of 16a0f89 - the last commit - with nothing else running; each
column a process of its own, each workload held to the interpreter's result:

| | interpreter | built-in tier | hir | hir, no hook |
| --- | --- | --- | --- | --- |
| http_ping | 9.26 ms | 0.81x | 0.82x | 0.93x |
| marshal | 4.78 ms | 0.71x | 0.72x | 0.76x |
| json_stream | 6.16 ms | 0.79x | 0.79x | 0.86x |
| sql_render | 5.13 ms | 0.82x | 0.81x | 0.83x |

At the end of docs/74 the hir column read 0.94x, 0.74x, 0.85x, 0.85x and the no-hook column 1.02x, 0.82x, 0.90x,
0.88x. The same table taken an hour and a half earlier, at 54fa42e - before section 1's last step - read
0.83 / 0.85 / 0.92, 0.71 / 0.70 / 0.77, 0.77 / 0.81 / 0.86 and 0.84 / 0.84 / 0.87: the built-in tier's own column
moved by two points between the two, so that is what a point is worth here. json_stream is the one with the most
generated code over the built-in tier's (13%), and it is the one made of generators: frames re-read after every
resumption.

The other suites (`glue`, `glue2`, `game`, `numeric`) I did not retake; docs/74's figures for them stand as taken.

## 3. The first pass

`paal/hir/passes/hoisting.py`. An exact int or float cannot change its value or its type whatever runs, so the
number read out of one that was made before a loop is the same every trip: the `UnboxInt` / `UnboxFloat` moves to
the block the loop is entered from. Its way out to the interpreter is then the frame on arriving at the loop's
first instruction, built from the header's own first state with each value that goes round the loop replaced by
what it is on the way in. Only for a loop with one way in, through a block that goes nowhere else, and whose
header is on every way to every one of its blocks - not a loop a generator is resumed into, not one with a
handler's entry in it.

It is worth 5 instructions in 113 on the loop it was written for, and nothing on the real programs, whose loops
call things. I built it because it was the agreed next thing and because the pieces - natural loops, a state at
the preheader, the verifier catching what I got wrong - are what the next passes stand on. The trip itself is
dominated by `FOR_ITER` over the list (some fifty instructions, by reading the code: the free-threaded build's
checks that the iterator and the list are this thread's) and the reference counting of the item; that, not the arithmetic, is where a
loop's time is.

## 4. Spliced bodies

- **Ways that meet again.** `v = a if c else b; return v`. The body was already lifted one way at a time, as a
  tree; a block two ways reach is now simply lifted once for each and counted once for each against the 48
  instruction limit. No join machinery needed.
- **Globals.** `GuardGlobal`: the callee function is known, so its globals are; the name is looked up when the
  caller is compiled, a guard asks each time - of a watched cell of the compile's own, filled when it is made -
  that it is still that object, and the body goes on with the object as a constant. A miss refills the word on
  the way out. So a method that reads a module constant, or calls a module function (whose body may be spliced in
  turn), can be a body. Where the cell does not fill when the code is made - globals the watcher does not key on:
  a dict with a key that is not a str - the guard could never pass, and the engine makes no code for that caller
  at all (the built-in tier takes it) rather than code that leaves at every call.
- **A bug.** `_splice` read the body's state before lifting a block and used it after; a call spliced *inside*
  the body leaves a new state, so any body with such a call and its return in one block was refused ("stack").

`./python x/hirwhynot.py <program>` (new) counts why attempts stop. `LOAD_GLOBAL` was 25 of 63 on http_ping and
24 of 32 on sql_render. It is now none, and the same attempts stop at `LOAD_ATTR` (an attribute read hir does not
type: 28) and `CALL` (a call that is not itself a body: 20). **Purity is a long tail and I have been walking it
one instruction at a time; I do not think the next step is another instruction.** docs/71 measured the same wall
from the other side: 83-86% of the calls the built-in tier does not splice are refused for purity.

What is not done, and what I think it is: a body with a loop, or with a call that is not a body, or a store,
needs its frame to exist when something in it can be seen. That is not a lifter feature; it is the frame
question of docs/72 - a frame made cheaply (by the callee's own prologue, or in line by the caller) instead of
through the runtime - and section 5 says the same thing more loudly.

## 5. An asyncio workload

`x/asyncbench.py`: coroutines awaiting coroutines, `async with`, an async generator, a queue between a producer
and four consumers, `gather` - a request path, nothing blocking. Each column is a process of its own; settled;
quiet machine:

| | one run | |
| --- | --- | --- |
| interpreter | 1.180 ms | |
| built-in tier | 1.184 ms | 1.00x |
| hir | 1.226 ms | 1.04x |
| hir, no hook | 1.316 ms | 1.12x |

Every function of the workload is compiled, by the engine named; nothing leaves to the interpreter once settled.
The real *sync* programs run in 0.71-0.82x of the interpreter's time (section 2). This one does not move.

**Where it goes** (one run, single-stepped; `footprint.measure` on the same workload):

| | interpreter | built-in tier |
| --- | --- | --- |
| all | 11.67M | 11.19M |
| the eval loop / generated code | 4.25M | 1.81M |
| paal's runtime | - | 2.25M |
| the rest of CPython | 6.38M | 6.07M |
| `__tls_get_addr` | 0.84M | 0.86M |

The generated code is less than half the eval loop it replaces. The runtime then gives nearly all of it back:
`paal_rt_eval_pushed_frame_known` 503k, `paal_call_known` 338k, `paal_eval_frame` 323k (the hook, entered for
every resumption C makes), `paal_rt_make_generator` 220k, `paal_rt_gen_resume` 174k, `paal_call_py` 140k,
`paal_send` 87k. A coroutine call is a frame pushed through the runtime, made into a generator, and then *sent
to* - through `gen_send_ex2`, back in through the hook, into the resume dispatch - and that round trip happens at
every `await`. The interpreter does all of it inside one loop (`SEND_GEN` pushes the coroutine's frame and goes
on). Per run here, read off the source: 250 requests, each four coroutines made, one async generator and eight
awaits - some 1,500 frames turned into generators and 2,400 sends, before the consumers' own.

**What one `await` costs** (`cd x && ../python callcost.py await_call async_with async_for method gen`:
instructions an iteration, single-stepped, the loop taken off; the coroutines driven by hand, no event loop):

| | interpreter | built-in tier |
| --- | --- | --- |
| a method call, not spliced | 436 | 428 |
| a generator's resume | 290 | 360 |
| `await o.astore(x)` - a coroutine that stores and returns at once | 1,295 | 1,442 |
| `async with o: pass` - two of those | 3,109 | 3,492 |
| one step of an async generator | 2,141 | 2,048 |

An `await` of a coroutine that never suspends is three method calls' worth in the interpreter, and the JIT makes
it 11% worse. That row is the workload above.

**The ceiling.** Of the interpreter's own 11.67M, the eval loop is 4.25M: 36%. The rest is asyncio's C (tasks,
futures, the loop's callbacks), making and freeing coroutine objects and frames, `StopIteration`s, reference
counts - none of it code a JIT of the program's functions compiles. So a JIT that made every bytecode of this
workload free would reach 0.64x, and one that also made its own runtime's frame handling free is where the
built-in tier would be at 0.80x (11.19M less 2.25M). Past that the wins are in not making the coroutine at
all - an `await` of a known coroutine function that does not suspend, run as a body - which is a design of its
own and stands on the same frames.

So for the code you say most of your real work is, the frames *are* the workload, and the JIT's answer to a
frame is still docs/71's 228 instructions. docs/72's sketch - the callee's code making its own frame, the resume
entered directly (150 instructions to about 40) - is no longer a 3-6% item on this shape; it is the difference
between 1.00x and something worth having. It is waiting on the three decisions of docs/72 section 7.

**And the warm-up.** Before it settles the same workload runs at 2.4 ms a run - twice the interpreter - for about
130 runs, then 1.9 ms for a few, then 1.2. The first tier is slower than the specializing interpreter (no inline
caches: shelved by decision), and a function that records no feedback waits for 64 compiled calls before it
tiers up (`_TIER_UP_THRESHOLD_NO_FEEDBACK`): here those are the functions called once a run, which hold the hot
loops. `x/asyncbench.py` first reported 1.57x because twelve rounds of warm-up had not got past this; it warms up
for 340 runs now and says why. How long a real server spends there depends on how its hot code is entered - a
long-lived coroutine is entered once and resumed for ever - and I did not measure one.

**With no hook** it is 1.12x: under `hookless=True` a generator's or a coroutine's body is resumed by the
interpreter whatever its function's entry is - the generator slots are not done (docs/74 section 10.7) - so this
workload's coroutines run in the interpreter there, and the 12% is what the session costs around them. For async
code the hookless mode is not ready.

## 6. Two things about measuring

- **`__tls_get_addr` is 5-8% of everything**, interpreter included: 55,000 instructions of a 990,000 instruction
  http_ping request, 0.84M of the async run's 11.7M. `libpython3.14t.so` has 2,325 call sites of it; paal's
  extension has none. It is what a thread-local read costs from a shared library, and this interpreter is built
  `--enable-shared`. A CPython linked statically into its executable does not pay it. Nothing to do in paal; a
  thing to know about the build you benchmark on and the one you deploy.
- **The stepped process is a fork.** Whatever the compile threads had queued for delayed freeing when it forked
  is freed by the child's first opportunity - inside the request being counted. On sql_render that was
  `free_work_item` and `process_queue` for 490,000 instructions, in hir's column only (its compiles end later),
  and for an hour it looked like a 26% regression from a change that had nothing to do with it. `x/hirdiff.py`
  now stops the compile threads and collects before the request it steps.

## 7. The program's objects, seen from the compiler

docs/75's rule was that what a compile thread runs resolves nothing where the program can change it. This is the
same rule one step on: **the compiler handles the program's objects, and must not let them run.**

- **The printer.** A graph is printed at every compile (its text is kept with the code). `Const` printed
  `repr(obj)`; that was a code object's constants and plain functions until section 4 made any global a spliced
  body reads a constant, and section 1 made modules ones - and `repr` of a module is a Python function of
  `importlib`. `paal/tests/test_isolation.py` failed on the next run with the caller's name in the message. The
  same line would have run a program object's own `__repr__` on the compile thread. The printer now names an
  object by its exact type, and a class through `type`'s own getter for its name (`ops.describe`): nothing the
  object, its class or its metaclass defines is called.
- **`isinstance`.** `isinstance(x, T)` asks `x` for its `__class__` when `type(x)` is not a `T`: a property the
  program wrote runs, and a `Mock(spec=some_function)` answers with the function type - after which the lifter
  read its `__code__`. hir's lifter, and then the built-in planner in the thirteen places it classified a
  class's attribute or a cached method this way, now ask `type(x) is T`. For the function and descriptor types
  that is the same answer for anything honest: they cannot be subclassed.
- **Where a subclass is not the same thing.** Reading the planner for that, one case where the difference is not
  about lies: `isinstance(value, classmethod)`. A subclass of `classmethod` or `staticmethod` may define
  `__get__` - `class classproperty(classmethod)` whose `__get__` calls the function is a recipe people use - and
  read off the class it is whatever that returns. The class-receiver plan (docs/54) pushed the function and the
  class regardless: `C.maker(i)` raised `TypeError: takes 1 positional argument but 2 were given` under either
  engine, where the interpreter returned the result. Only exactly a `classmethod`, exactly a `staticmethod`, are
  planned now. `paal/tests/test_class_method_reads.py`; the soak had not met one.
- **A constant's type.** With objects as constants the lifter recorded `type(obj)` as known. A module's
  `__class__` can be assigned, and a class's, and any instance's of a class written in Python: a recorded type
  would have been believed after it stopped being true, and a field read through it. It is recorded only where
  it cannot change (the builtin immutables, functions). A test assigns `__class__` on a constant object and reads
  it as the new class.

I did not audit every place the built-in tier touches a class or a function at compile time, only the
`isinstance` checks against builtin types. `getattr` on a class through a metaclass that overrides attribute
lookup, and `hasattr`, are the same question and are still asked in places.

## 8. What was run

Everything below from a snapshot of the commit named (a detached worktree with the built extension copied in), so
that the working tree stayed editable; `./python` is the PGO+LTO interpreter.

| what | on | result |
| --- | --- | --- |
| the whole tree, `pytest paal -n 30` | 8e4e80b | 3410 passed, 169 skipped, 8 xfailed |
| the suite under hir, `pytest paal/tests --engine hir` | 8e4e80b | 447 passed, 232 skipped |
| ... with no hook, `--engine hir --hookless` | 8e4e80b | 426 passed, 253 skipped |
| hir's own tests and the isolation tests | 16a0f89 | 188 passed, three runs |
| full soak, the built-in engine (`python -m paal.tools.soak --full`) | 8e4e80b | 111 modules, 0 differing (2 known) |
| full soak, hir (`--full --engine hir`) | 8e4e80b | 111 modules, 0 differing (2 known) |
| full soak, hir with no hook | 54fa42e | 111 modules, 0 differing (2 known) |
| quick soak, hir with no hook | 8e4e80b | 24 modules, 0 differing (1 known) |
| emulated arm64 (qemu-user): hir's tests and the isolation tests | c0b4ea1 | 185 passed |
| `x/soakrerun.py test.test_dynamic`, 320 runs under hir and 320 under the built-in engine | a767c65 | none died |

8e4e80b is the last commit that changes code; 16a0f89 after it changes two tests. Before those, on the way: full
soaks under hir, hir with no hook and the built-in engine at 54fa42e (111 modules each, 0 differing), and under
hir again at c0b4ea1 (the same). The two "known" are docs/62's `test_slots` and `test_super_deep`.

What failed, and what it was: `test_jit_threads_take_no_signals.py::test_a_virtual_timer_never_fires_after_its_
handler_disarmed_it` in some runs made while the soaks had the machine (docs/74: it fails under load in every
mode, the interpreter's column included; I have not found why); one rote lifecycle test once, in a whole-tree
run beside the emulated arm64 suite, which passed three times alone; two tests of this block's that failed now
and then in a full run for reasons of their own, both found and fixed in 16a0f89 (a fake `len` that recursed
through `threading.current_thread()`; an assertion about a method other tests had profiled with odd objects);
and, on emulated arm64, the two
surface tests of `test_isolation.py` do not finish in an hour (every builtin call through a Python wrapper, under
an emulator) and were left out there. `paal/hir/tests` must not be run with `--engine hir` in one pytest run with
the hookless tests: a hookless session cannot be followed by a hooked one in the same process, and 57 tests then
fail on that and nothing else.

Not run: macOS (yours to run, as before); the `glue`, `glue2`, `game` and `numeric` timings.

## 9. Tools added

| | |
| --- | --- |
| `x/hirdiff.py <program>` | one request under hir and under the built-in tier, the difference by function |
| `x/hirgeneric.py <program>` | what stays a bytecode instruction in hir's code, by opcode, and whether a plan is under it |
| `x/hirwhynot.py <program>` | why hir's splicing attempts stop, by reason |
| `x/asyncbench.py` | the asyncio workload four ways |
| `x/callcost.py await_call async_with async_for` | what an `await` costs, beside what a call does |
| `x/regcheck.py code.s` | docs/75: reads of a register no path wrote, over a function's machine code |
| `./python -m paal.tools.surface` | docs/75: what compile threads call in the shared builtins |

## 10. Next, as I see it

1. **Your three answers on the callee-made frame** (docs/72 section 7: the entry word's lifetime, uncounted
   calls, a switch while it soaks). Sections 4 and 5 are two more measurements of the same thing. I did not build
   toward it; it was yours to decide and still is.
2. With it: the resume entered directly, then `SEND` to a coroutine whose code is compiled without leaving
   compiled code at all. That is the async path.
3. The first tier's cost during warm-up, if servers that start under load matter: a lower no-feedback threshold
   is one line and a measurement; inline caches in the first tier is the shelved decision.
4. hir's remaining 0-3%: the cached attribute reads and stores lifted as section 1's globals now are - a guard,
   then the value, the miss the interpreter's - instead of an instruction run on the frame; raise and handlers in
   hir's own code (the built-in tier's elided exceptions are not handed over).
5. The hookless generator slots, before hookless is offered for async code.
6. The rest of section 7's audit: every `getattr` and `hasattr` the planner makes on a class of the program's.
