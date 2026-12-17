# 72 - What a call is made of: the last ways in through C, arm64's selector, and the frame to build next

2026-11-16. Four hours, agreed after docs/71: the two remaining ways into a function that go through C, then
arm64's instruction selection; the spliced body in a real frame was to have its design agreed first, so it is
described here - with the instruction-by-instruction account it rests on - and not built.

Every table has its command. Instruction counts are single-stepped on amd64 (exact), against the PGO+LTO
interpreter; arm64 counts are static, or predicted from amd64's block counts, and say which.

## The short version

1. **The ways in through C are done, and were worth less than I said.** `f(*args)`, a callee that takes `*args` or
   `**kwargs`, and a generator's resume now reach their frame from the runtime without CPython's general call and
   the hook (29a58bf). json_stream goes from 0.760x to 0.735x of the interpreter's instructions and sql_render
   from 0.783x to 0.745x; http_ping and marshal do not move. A class called already had its direct path (docs/43)
   and, where `__init__` only stores, no frame at all; what is left of it is allocation. I estimated "7-10% of
   sql_render" for the two shapes and "5-15%" before that: the two delivered 4%.
2. **Why not more: a frame entered through the runtime costs 221 instructions however it is reached**, and they are
   not waste - one function or two, the count is the same (I merged the two of a known call into one and it did
   not change). A call not spliced is 421 instructions: 221 in the runtime (the frame made: 78; the tests, the
   entry and the frame torn down: 143), 119 in the callee (66 of its own code around a 53-instruction attribute
   store), 81 in the caller around the call. Section 3 is that account, from `x/calltrace.py`.
3. **Even a spliced call is 80 instructions for a body that returns its argument**: 22 for the method cache's
   guard, the rest the call's window written to the frame and closed again, and reference counts taken and given
   back. And the loop both are measured in spends 75 instructions a trip getting the next item of a list, 35 of
   them re-proving what cannot have changed. Those are the two things after frames.
4. **arm64's selector is done** (a6e7409, 7bd6610, ab31fbe): constants as immediates, addresses folded into loads
   and stores, a branch on zero testing the register. Our arm64 code for the JIT cases goes from 1.73x amd64's
   instructions to 1.23x; weighted by what the four workloads execute, from 1.82x to 1.14x - a predicted 15%
   fewer instructions a request on the M4, *not measured there*.
5. **paal's tests now run on emulated arm64 Linux in this container** (qemu-user, a cross-built CPython 3.14.10t;
   scratch, not in the repo: section 6). With the new selector and everything else here, all 816 tests that fit
   in its 45 minutes pass - ten of them only once the machine was quiet enough for their deadlines. It is the
   first time the JIT's arm64 code has run anywhere but on your machines.
6. **Fidelity, found by the soak and fixed**: a signal that arrives during a call is handled when the call returns,
   as ceval's CALL does it - at no cost on the path that has none pending (e18e55e). CPython's `test_signal`
   died of it on every run. And two miscompiles in pyqbe, both qbe's own, found by a random-program test the
   arm64 work added (7b7e9b4): a branch on stale x86 flags after a shift by zero, and a partly forwarded load
   left unmasked.
7. **What to build next** (section 7) is the callee's frame made by the callee's own code, entered straight from
   the caller: 221 becomes about 75, on every call that has one known callee - 3-6% of each workload's
   instructions - and it is the entry the merged body and anything hook-free need anyway. It needs three
   decisions from you, listed there.

## 1. What landed

`python x/callcost.py` (the call alone: an iteration of a loop making it, less the loop's own; instructions):

| | interpreter | f61e3a8 | now |
|---|---|---|---|
| `o.store(*args)` | 1,510 | 1,416 | 1,210 |
| `o.store(*args, **kwargs)`, the dict empty | 1,936 | - | 1,683 |
| `va(x)`, `def va(*args, **kwargs)` | 1,023 | 1,373 | 1,127 |
| one resume of a generator | 290 | 388 | 356 |
| a method called, not spliced | 436 | 420 | 410 |
| a method called, spliced | 347 | 80 | 79 |
| a class called, `__init__` storing its argument | 1,289 | 806 | 804 |
| a class called, `__init__` doing more than that | 1,452 | 1,449 | 1,447 |

`python x/real.py step WORKLOAD builtin OUT UNITS`, instructions a unit of work, and of the interpreter's:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| interpreter | 1,800K | 722K | 20.91M | 2,289K |
| docs/71 (f61e3a8) | 992K (0.551x) | 503K (0.697x) | 15.88M (0.760x) | 1,793K (0.783x) |
| now | 992K (0.551x) | 501K (0.694x) | 15.37M (0.735x) | 1,706K (0.745x) |

**`f(*args)`.** ceval pushes the frame of a Python function called with `*args` itself (`_PY_FRAME_EX`) - but not
under an eval-frame hook, so every such call went PyObject_Call -> the method's vectorcall -> the function's ->
`_PyEval_Vector` -> the hook. `paal_call_function_ex` now does what ceval does when the callable is a Python
function, or a bound method of one, the arguments an exact tuple of at most eight, and there are no keywords (an
empty `**kwargs` dict is none): a reference of the frame's own to the function, the method's self and each item,
the interpreter's own binding (`_PyEvalFramePushAndInit`, which CPython exports - so defaults, the callee's own
`*args`, and every TypeError are the interpreter's), and the frame evaluated as any frame we push is. The window
is not touched: its contract with the generated code is the general path's. What is left of the 1,210 is not
the call: 490 of it is `o.store` read in the plain form - a bound method made by the generic attribute lookup and
freed again, which the interpreter pays too.

**A callee with `*args` or `**kwargs`.** The direct call (docs/42) refused these and they went to the function's
vectorcall. They now take ceval's `_PY_FRAME_GENERAL` / `_PY_FRAME_KW`: the same push, the window's references
moved as ceval moves them, with the window still on the caller's visible stack while the binding allocates. This
was the one row where we were *worse* than the interpreter by a third; it is still worse by a tenth, all of it
the tuple and the dict being made and freed around a frame entered through the runtime.

**A generator's resume.** FOR_ITER and SEND reached a compiled generator through tp_iternext or am_send,
`gen_send_ex2`, `_PyEval_EvalFrame` and the hook. `paal_rt_gen_resume` is those in one function: every test made
before anything is touched (the generator suspended or just made; native code as the hook decides it; nothing
pending in the eval breaker; room), then `gen_send_ex2`'s prologue, the hook's entry for a resume, and
`gen_send_ex2`'s reading of the result. Anything else - a finished or running generator, a value sent before the
first resume, a pending signal - is the general way, untouched. It is read as `gen_send_ex2` reads it, so a
generator resumed by two threads at once is no more and no less safe than it was. 209 instructions of C around a
resume became 175: the function is 150 instructions of tests that all have to be made. json_stream resumes a
generator 19,800 times a call of the workload - 13,700 of them through SEND - so that is where it shows.

**A class called** was the second shape I promised, and it turned out to be done: `paal_call_class` (docs/43) is
ceval's CALL_ALLOC_AND_ENTER_INIT, and a class whose `__init__` only stores its arguments is constructed with no
`__init__` frame at all (docs/45, 54): docs/71's table had 1,177 for it, taken a few commits before its end; on
f61e3a8 itself it measures 806. `x/callcost.py --where class_init` says where those are: 460 are the object
allocated and freed. For an `__init__` that does more, a plan per site (the type's version guarded, the
`__init__` and its code state pinned) would save the lookup and the dispatch - about 200 of 1,452, 1% of a
workload. Not built: what is left after it is the same 221 again, and the same answer.

Not built either: a keyword call bound at compile time. `kw` costs 682 against a plain call's 410, the difference
all `paal_bind_args`; but the workloads' keyword calls are of functions like `json.dumps(obj, **kw)`, which the
second item above now takes, and the rest is under 1% of any of them.

## 2. Tools

- `x/callcost.py --where VARIANT`: an iteration's instructions by function, under each engine.
- `x/calltrace.py VARIANT [--asm]`: one settled iteration, in the order it runs - the runs of instructions in each
  function, or every instruction. Section 3 is its output.
- `x/callcost.py` has the variants `ex_kw`, `varargs` and `class_call` now.

## 3. One call, instruction by instruction

`python x/calltrace.py method`: `for x in [o] * n: o.store(x)`, `store` a method that sets an attribute and
returns its argument - not pure, so not spliced. One trip round the loop, 508 instructions:

```
   136  generated: method           the list's next item (75), the method cache's guard (22), the window (10),
                                    the known call's guard (12), the frame's state and the call (17)
    78  paal_call_known             room on the data stack; the frame's twelve fields; the arguments moved
    79  paal_rt_eval_pushed_frame_known    this thread, this session, READY, monitoring, the entry, nothing to
                                    count, the bytecode copy; room on the machine stack, the Python depth; the
                                    frame linked, the entry called
    32  generated: O.store          prologue (13): five registers saved, the arguments taken; then the store's setup
    53  paal_store_attr_values      the attribute stored
    34  generated: O.store          the result made, the epilogue
    64  paal_rt_eval_pushed_frame_known    the depth given back, deopt? yield? the frame unlinked, its two locals
                                    closed, its function and code released, the data stack popped
    32  generated: method           the result checked and stored, the eval breaker read, the result dropped
```

The empty loop is 87 of those, so the call is 421; 221 of it is the three runtime rows, and none of the 221 is
the callee doing anything. Merging `paal_call_known` and `paal_rt_eval_pushed_frame_known` into one function, as
docs/69 did for the general call, changed nothing - to the instruction (the experiment is not in the tree).
The instructions are tests and stores that the design requires each time: is this still the session, is the
code still READY, is anything monitoring, is a tier-up being counted, is there room - eight questions whose
answer was yes the last ten million times - then a frame filled field by field and emptied slot by slot.

(One thing the trace did catch: the generator's resume made a third caller of the function that moves a frame
to its thread's copy of the bytecode, the compiler stopped inlining it, and every call paid 7 instructions for
it. Its test is now forced in line and the move kept out of line, which took 10 off: the call is 410 by
`x/callcost.py` where docs/71 had 420.)

`python x/calltrace.py spliced --asm`: the same loop calling `same(self, x): return x`, which *is* spliced, is 166
instructions: 79 for the call. No frame, no runtime - and still: the method cache's guard (22: the type, its
version through a 64-bit constant and a load, the instance's inline values valid, the keys' version); the
function, the receiver and the argument each written to the caller's operand stack (the "window"), with a
reference taken for the argument; the body's `return x` taking another; then the three window slots read back,
emptied and tested one by one, and the result's reference dropped by the POP_TOP. An optimizer that kept the
window in registers and saw both ends of each reference would emit the guard and nothing else.

And the loop itself: 75 of the 87 are FOR_ITER over a list - the iterator's type, that this thread owns it and
holds the only reference, that it still has its list, that this thread owns the list or it is shared, the index
against the size, the items pointer, the index against the capacity, the item not NULL, its reference taken by
the three-way protocol - every trip. 35 of those are facts about the iterator that cannot change while it sits
in its stack slot.

So there are three costs, each structural, in the order they show in the workloads:

| | today | what it should be | what it takes |
|---|---|---|---|
| a frame entered | 221 + the callee's own prologue | ~75 | section 7 |
| a spliced call's window and counts | ~55 beyond its guard | ~0 | the operand stack and borrowed references kept in registers across a splice |
| a list's next item | 75 | ~40 | the iterator's invariants proved once before the loop |

## 4. A signal after a call

ceval ends CALL, CALL_KW and CALL_FUNCTION_EX with its periodic check: a signal that arrived during a C function
runs its handler before the next instruction, inside whatever `try` or `with` is around the call. The generated
code looked at the eval breaker only on back-edges, so the handler ran wherever the next loop was - in
straight-line code, after the function had returned. `signal.raise_signal` and `os.kill` hide this (they check
for signals themselves before returning); a C function that does not - `signal.pidfd_send_signal`, anything
through ctypes - shows it, and CPython's `test_signal` died of a KeyboardInterrupt outside its `assertRaises` on
every run (the item docs/71 left open).

The generated code already read the eval breaker after every call, to compare its instrumentation version with
the one at entry (docs/41). The breaker *is* the version when nothing is pending, so that compare is now made on
the whole word - an instruction less - and when it is not the version that moved, the pending work is run as a
back-edge runs it, with the frame as the call left it; what it raises is raised at that CALL. The helper is not
handed the frame and the block after it is a named join, so the passes that hold the stack pointer's store back
and keep a slot's value in its register lose nothing on the path that has nothing pending: the method call above
was 515 instructions before the change and 515 after it (517 in the first version, which passed the frame; the
508 of section 3 is with the inlining fix as well).

`paal/tests/test_signal_after_call.py` raises through libc's `raise` (ctypes) in a `try`, a `with`, `*args`, a
keyword call, a generator, straight-line code, and with a handler that rebinds a float local through `f_locals`;
each compares the handler's view of the frame with the interpreter's. All nine fail on f61e3a8.

**And the JIT's own threads take no signals.** With that fixed, `test.test_signal` under the soak was the same
as plain in two runs of three and in the third differed in `test_itimer_virtual`: an ITIMER_VIRTUAL expiry
noted after the handler had disarmed the timer. That timer counts the whole process's CPU time, the compile
threads use some, and the kernel hands a CPU timer's signal to the thread that was running when it expired - a
compile thread as often as not, at a moment unrelated to what the main thread is doing. Python still runs the
handler on the main thread, but when it gets to; in a program with one thread the expiry arrived between two of
its instructions. The compile threads now block every asynchronous signal (the synchronous ones, a fault's, stay
theirs), so the kernel hands a signal to the program's threads as if ours were not there - on Linux for the CPU
timers, on a system that hands a process's signals to any thread for all of them. A compile worker, which is a
process of its own started from such a thread, unblocks them again. (The mask is set through the C module,
`_signal`: `signal`'s own functions turn every signal number into an enum member, and four compile threads
doing that at startup was enough of the enum machinery for it to be queued for compiling - four stray
compiles in every settled workload, seen in `x/real.py time`'s list of what is compiled.)
`test_jit_threads_take_no_signals.py`: a signal sent to a compile thread is never handled, one sent to the
process is, and - CPython's own test, with the compile thread kept busy - no call of the timer's handler
begins after it has disarmed the timer; all three fail without the mask. Under the soak on the final tree,
`test.test_signal` is the same as plain in four runs of four (with `test_threadsignals`, `test_subprocess`,
`test_faulthandler` or `test_call`; `test_threading` differed once in a timing test, with the machine at a
load of 80).

## 5. arm64's selector

Done by a fork of this session in a worktree of its own, cherry-picked here as four commits; nothing outside
`paal/pyqbe` changed, and no amd64 or rv64 golden.

- **Immediates** (a6e7409). add and sub take a 12-bit immediate, or one shifted by 12 (an add of a negative is
  the sub of its positive); and, or and xor a bitmask immediate; shifts their count. A shift by zero stays in
  register form (there is no `lsl #0`).
- **Addresses** (7bd6610). An `add base, offset` whose every use is the address of a load or a store, the offset
  a multiple of each access's size and at most 4,095 of them, is not computed: the accesses take `[base,
  #offset]`. It is a memory operand as amd64's are, which the spiller and the register allocator already keep a
  base register for.
- **Branches** (ab31fbe). A `jnz` on a value in a register is `cbnz`; a single-use compare with zero in the
  jump's own block is `cbz`/`cbnz` in the compare's class. `tbz` is left out: it reaches 32 KB and our
  functions' cold blocks are further than that.
- **A random-program test** (80566e9): `paal/pyqbe/tests/fuzz.py` generates IL, compiles it for each target and
  compares what it prints under qemu with an interpreter of the IL.

Static, the 43 JIT cases (`golden/jit`; amd64 is 168,604 instructions throughout):

| | arm64 instructions | of amd64's |
|---|---|---|
| before | 292,240 | 1.733x |
| immediates | 243,223 | 1.443x |
| addresses | 214,213 | 1.271x |
| branches | 206,863 | 1.227x |

Weighted by how often each block of the four settled workloads runs (amd64's stepped counts applied to the arm64
code for the same IL - a prediction, not a measurement on arm64): generated code at the optimizing tier goes
from 1.82x amd64's instructions to 1.14x; for the whole process, about 15% fewer instructions an HTTP request
and 14% over the four. What is left is the 64-bit constant: `movk` is a fifth of the instructions that remain
and 13% of those executed, and wants the constant pool or PC-relative loads that amd64's direct calls want too
(docs/70).

Validated there: boundary tests of every new form (`test_arm64_selection.py`: which form the text has, the
binary emitter's bytes against GNU as, and the results under qemu - 732 functions for immediates, 442 for
addresses, 22 for branches, two of them with the tested value spilled); the corpus under qemu; 1,784 random
programs whose new arm64 code prints exactly what the old did; the JIT cases' binary encodings against GNU as.
And here, the first time any of it ran as the JIT's own code: section 6.

## 6. arm64 in this container

A separate agent built, in scratch, what runs paal's tests on aarch64 Linux under `qemu-aarch64` user-mode
emulation: CPython 3.14.10 free-threaded, glibc, cross-compiled by the host clang against a sysroot of Ubuntu
arm64 packages; `run.sh` runs it, `build_rt.sh` builds the extension for it in a copy of the tree. Emulation is
8-20x slower, so its plugin slows the tests' own clocks to match. It is not in the repository (a sysroot, a
CPython build, 1 GB); `README.txt` there has every command, and it can be rebuilt in two minutes.

On the final tree (the new selector, and everything else above), `paal/tests`, `paal/baseline`, `paal/rote` and
`paal/cpy` with 16 emulated workers: 806 passed and 10 failed in the 45 minutes it was given (96% of the way
through), with this machine at a load of 60-80 from the soaks. The ten are waits on the wall clock - the tests
that drive a function to the optimizing tier and compare what it compiled, and three thread-stress tests - and
all ten pass when run again by themselves with the machine quiet. On f61e3a8, before any of this, the same
setup had the same kind of failures and one more that no patience cured - section 8's re-tier policy - which
passed in this run: its compile sits near the policy's one-second line. No crash, no wrong result, in either.

What it does not show: stack alignment faults (qemu does not raise them), a stale instruction cache, arm64's
weaker memory ordering, 16 KB pages, anything macOS. The M4 is still the test of those.

## 7. What to build next: the frame made by the callee

The three runtime rows of section 3 are 221 instructions of which the callee's own compiled code could do
everything, knowing statically what the runtime finds out each time:

```
caller, at a call whose one callee is known (guarded as today):
    the eval breaker against this frame's version at entry   (pending work, or monitoring changed: today's call)
    e = code_state->direct                                   (one load: the callee's direct entry, or NULL)
    if e == NULL: today's call                               (not READY, a tier-up counted, call statistics on)
    call e(tstate, caller_frame, window, thread id)
    NULL: the error path, as today

callee's direct entry (a second prologue on the same body):
    the session's generation against the one it was compiled in; its own code's monitoring table against NULL;
    room on the data stack, the machine stack, in the Python depth           -> any "no": today's call, from here
    the frame, in line: reserve it; twelve stores, nine of them constants; the arguments moved from the window;
        the caller's stackpointer dropped; the frame linked and made current
    ... the body, as compiled today ...
    epilogue: the frame unlinked; its locals closed - each one's kind known; the data stack popped
    a guard that misses: the frame handed to the interpreter as today, its result returned to the caller
```

About 13 instructions at the site and 65 in the callee, where there are 221 + 13: **~155 fewer on every call of
a known callee** that is not spliced. Over docs/71's counts (350 such calls a unit of http_ping, 640 of
sql_render, 105 of marshal, 2,250 of json_stream) that is about 5.5% of http_ping's and sql_render's
instructions, 3% of marshal's, 2.5% of json_stream's - estimates, from a count of calls and a sketch of an
entry; my last two were high. The generator's resume gets the same entry (its frame exists already: 150 ->
about 40), which is json_stream's 6,600 resumes a unit: another 4-5% there. And the
machine stack a recursion level uses falls from 144 bytes toward the callee's own frame, which is the
`test_super_deep` caveat below.

It keeps every promise: the frame is real, linked and current while the body runs, so whatever the body calls
sees what it would have seen; a deopt is the one we have; nothing runs twice.

It is also the piece everything after it stands on. The merged body of docs/71 section 7 is this prologue and
epilogue emitted at the call site around the callee's body, where arguments are values instead of loads,
and where the purity rule goes; a virtual frame - reserved, filled only at a call out, a deopt or an error - is
the same stores moved later. And the direct entry word is what a call from C that wants no hook would read.

What I need from you before building it:

1. **What replaces the eight tests.** Today every entry asks: is this thread the compiler's, is this the
   session, is it this session's generation, is the code READY, is anything monitoring it, has it an entry, is
   a tier-up being counted, are call statistics on. Under the sketch above: the first is moot (native code never
   runs on a compile thread); the generation is one compare in the callee against a word the runtime keeps
   (uninstall changes it, and nothing has to be walked - there is no list of code states to walk, they hang
   off the code objects); READY, the entry, the tier-up and the statistics are folded into whether
   `code_state->direct` is set, which the runtime sets and clears at the four places those change (attach,
   disable, a tier-up armed or fired); monitoring is the caller's compare of the eval breaker with its own
   entry's version - which it makes after every call now, and would make before this one too - plus the
   callee's test of its own code's table for local events. That last is the one I want your eye on: it says "a
   frame entered natively may enter its known callees natively for as long as the instrumentation version has
   not moved since it was entered", which is today's rule read from the caller's side.
2. **Counting.** A function entered directly is not counted (as today's fastest path is not, once nothing is
   armed). With `call_stats=True` everything takes today's path. Fine?
3. **A switch while it soaks.** `install(direct_entries=True)`, off by default until it has had a full soak under
   both engines and a run on the M4, then on and the switch removed. Or straight to on?

Then, in order: the direct entry for calls; the same for a generator's resume; the merged body (the inliner's
existing plans, with a real frame where the body is not pure) - each its own block of work with its own numbers.

## 8. Found, and open

- **A function whose vectorcall was replaced is called as if it had not been** (found by the last soak of the
  block, in `test_call`, which had just joined the full set; f61e3a8 fails the same). After
  `PyFunction_SetVectorcall(f, other)` a call of `f` must go through `other`; ceval's own direct frame pushes
  are all behind "its vectorcall is the function's own", and ours - `paal_rt_call_py`, the known calls, the
  getter, `__init__`, and today's `*args` path - are behind nothing, and neither is a spliced body. CPython's
  `test_setvectorcall` fails under the rote engine once its caller is compiled (`'overridden' != 11`); the
  built-in engine passes it only because that caller never leaves the first tier, which calls through the
  vectorcall. Not fixed: `_PyFunction_Vectorcall` is not exported, so the address has to be taken from a
  function at start-up, and the test belongs on every path that pushes a frame (three instructions each) and,
  for a splice, in its guard - which is the function-version question docs/70's hook-free notes already ask.
  Until then the rote engine's full soak shows this one test.
- **Deep recursion** (CPython's `test_call.test_super_deep`, which was in neither soak set; f61e3a8 differs the same):
  90,000 levels deep the interpreter is on no machine stack at all and we are on 144 bytes a level - 8 MB at
  56,000 - and raise `RecursionError: Stack overflow`. Now in CAVEATS.md.
- **The re-tier policy is on the wall clock.** A caller is re-tiered for its pending splices only if its compile
  took under a second (`_RETIER_MAX_COMPILE_S`, docs/53). Under emulation every compile takes longer, and
  `test_property_getters_are_spliced` failed there on f61e3a8 for that reason alone - the getter was never
  spliced - and passed on this tree, a compile a little under the line instead of a little over. It is the
  same on a machine loaded enough - and it means the M4 and the Zen do not make the same decisions. A measure
  that does not depend on the machine (the code's size) would; it changes which functions get re-tiered, so it
  is yours to call.
- **pyqbe, from the random-program test, not fixed**: amd64's if-conversion fails a check on about one random
  program in six (a compile that fails, not a wrong one - the function stays in the tier it was in); a constant
  shift count above 255 is written as it is in amd64 text (the binary emitter the JIT uses takes its low byte,
  which is the same shift). With the test in the tree, amd64 passes 68 of 100 seeds and arm64 399 of 400.
- **`test_dataclasses.test_original_class_is_gced`** differed in two of this block's ten quick soaks under the
  built-in engine (round 2, the same subtest both times: a class the test has just replaced, and expects
  collected, is still alive). It is not this block's: a loop making such classes sees one survive a collection
  in about a tenth of its rounds on f61e3a8 (12 of 92 rounds, 3 of 87) and on this tree alike (9 of 91, 8 of
  82), and never without the JIT (0 of 1,164) - CAVEATS.md's "a type the recording code has just met is kept
  until the compile thread next looks", with nothing but paal holding the class. The soak tool now reports it
  as known.
- **x18 on macOS** (noticed by the arm64 work, not changed): a store to a stack slot more than 4,095 access-sizes
  from the frame pointer uses x18 as its scratch register on the non-Apple arm64 target, which is the one the
  JIT uses on every OS - and macOS reserves x18. No JIT case has a frame anywhere near that (the largest is
  3 KB; it takes 16-32 KB), and no golden contains the register; the Apple target's path (v31) works on both.
- **A collection's leftovers in the stepped stretch.** After the signal change, about half the 4-unit stepped
  measurements of sql_render came out at 2.26-3.3M instructions a unit instead of 1.71M (f61e3a8 alongside: four
  identical; the bisect over this block's trees puts it at that change). The same generated code to the
  instruction; the rest is `process_queue` and `free_work_item` in the main thread - QSBR's delayed-free queue.
  Run under a debugger, the frees are queued by the cyclic collector (`gc_collect_main -> delete_garbage ->
  dict_tp_clear`): sql_render makes cyclic garbage, a collection frees the cleared dicts' storage through that
  queue - 76,000 frees in 25 seconds of the workload - and CPython pays the queue at a later check for pending
  work. Those checks now come after calls as well as on back-edges, and the moment moved into the stretch. It
  is not more work: the mean wall time over 30,000 units is 237.5 us a unit on f61e3a8 and 220.6 now (best
  round 227 and 211; `x/real.py time` now prints both), over a 40-unit stretch neither tree pays any (1,789K a
  unit and 1,702K), and resident memory is flat on both. `x/real.py step` now insists on an idle JIT (on a
  loaded machine `wait_jit_idle`'s own deadline passes), then collects and warms up again before the stretch;
  six measurements after that: five between 1,704K and 1,710K, one at 2,131K. The table in section 1 is the
  five.
- **Background tests and SIGINT**: a test run started in the background from a non-interactive shell inherits
  SIGINT ignored, and the two "is it interruptible" tests then time out on any tree. It cost twenty minutes
  before I saw it was not the change under test; the runs here go through `timeout`, which resets it.

## Validation

On the final tree:

- `pytest paal`: 3,214 passed, 167 skipped, 8 xfailed. `make check` clean. Every `paal/_rt/*.cc` with
  `-U__linux__ -fsyntax-only` under clang++ and g++: clean.
- The quick soak under each engine: 24 modules, 0 differing (1 known).
- **The full soak under each engine on 1e342e7: 109 modules, 0 differing (1 known)**, 26.2 and 26.6 minutes on a
  loaded machine. **And again on the final commit, with the two modules added (111): the built-in engine 0
  differing (2 known), 19.0 minutes; the rote engine 1 differing (2 known), 20.3 minutes** - `test_call`'s
  `test_setvectorcall`, which is section 8's first item, fails the same on f61e3a8, and is not this block's.
- `pytest paal/pyqbe` with a cross compiler on PATH (the corpus and the new cases executing for arm64 under
  qemu): 1,692 passed.
- The emulated arm64 run of section 6.

`paal/tools/soak.py` now knows two more differences as the JIT's own - `test_original_class_is_gced` (section 8)
and `test_super_deep` (CAVEATS.md) - recognises a subtest's id as its test's, and has `test.test_call` and
`test.test_signal` in the full set: 111 modules from here on.

Seen once each on the way, under load, and not again: `test_deopt_inside_a_handler_reraises_in_the_interpreter`
(docs/42's open flake - this time with its reason captured: the compile was refused with "tracing/profiling/
monitoring is active", so something earlier in the same test worker had left it so),
`test_generators_match_the_interpreter` (a
generator still at the baseline tier when its tier was asserted; 16 of 16 alone, on this tree and f61e3a8), and
rote's `test_compiled_cold_it_exits_once...` (a look counted after "nobody looking").

## What is where

- master: 29a58bf (the three ways in, `x/calltrace.py`), a6e7409 / 7bd6610 / ab31fbe / 80566e9 (arm64's
  selector, the random-program test), 7b7e9b4 (pyqbe's two miscompiles), e18e55e (the signal after a call),
  1e342e7 and the commit after this file's (the compile threads' signal mask; CAVEATS.md), and this file.
  29a58bf and e18e55e need `make build`.
- On the M4: `make build`, then `./python x/score.py` for the four workloads against the interpreter - the
  first run of the new selector on hardware, and of everything since f7197fa.
- Scratch, not in the tree: the emulated arm64 CPython (section 6), and the arm64 measurements' scripts.
