# 80 - Direct entries: the frame made by the callee

2026-11-19, the four hours after your answers to docs/72 section 7 and docs/79 section 8: "YES to direct entries!
And sure, go for generator resume too. ... after you work on direct entries spend time on the virtual-timer test ...
move towards completing the decoupling of hir and baseline." In that order. The counting version compiled on demand
was not started.

Instruction counts are one call or one request single-stepped on amd64, against the PGO+LTO interpreter's build;
times are `x/hirbench.py real` on the same machine, idle. Every number has its command.

## The short version

1. **Direct entries exist, behind `install(engine='hir', direct_entries=True)`, and they are not a win: fewer
   instructions, more time.** A call that stays a call is 48 instructions cheaper (85 with the first form of the
   entry); one request was one and a half to five per cent fewer instructions; and http_ping takes **five per
   cent longer**, the other three programs the same. The switch stays off. Sections 1 to 5.

   | `x/hirbench.py real`, ms a call | interpreter | built-in | hir | hir, direct entries |
   |---|---|---|---|---|
   | http_ping | 9.63 | 7.78 | 7.11 | 7.47 |
   | marshal | 4.80 | (5.90) | 3.21 | 3.19 |
   | json_stream | 6.26 | 4.94 | 4.51 | 4.54 |
   | sql_render | 5.13 | 4.20 | 4.08 | 4.10 |

   http_ping again, four more times, the two columns in both orders: 6.88 / 7.54, 6.83 / 7.24, and with direct
   entries timed first 7.27 / 6.93, 7.29 / 6.97. Section 11. (The built-in tier's marshal is an outlier of that
   run: 3.28 in docs/79.)
2. **Why is not known.** It is not the entry's bytes, which was my first answer: an entry a function (885 bytes
   each, a fifth more cache lines executed a request) and one entry for the whole process time the same. The tree
   has the one. Finding where the cycles go is the first thing to do next - section 10.
3. **Three kinds of site use the entry.** A call of the site's one known function. A call of anything else that
   turns out to be a function - its code's state found through the code, in line. A loop over a generator -
   through a stub that resumes the generator's compiled code. Sections 2, 3.

   | one call, instructions over the empty loop (`x/callcost.py`) | interpreter | built-in | hir | hir, direct entries |
   |---|---|---|---|---|
   | `function`: one known function | 492 | 451 | 437 | 389 (353 with an entry a function) |
   | `poly`: a method of four classes in turn | 728 | 648 | 647 | 604 (562) |
   | `gen`: one step of a generator | 290 | 361 | 374 | 320 |

4. **The virtual-timer test: signal delivery is as docs/72 left it, and the test was wrong about its process.** A
   pytest-xdist worker has a second thread that takes signals; plain CPython with no JIT fails the same scenario
   the same way when it has one (`x/sigthreads.py`). The test runs its scenario in a process of its own now.
   Section 6.
5. **hir imports five names from the baseline package, where it imported ten.** Section 9. That is the cheap half.
6. **Your M4** (your message at the end of the block): the tests pass there with `--direct-entries` and the soak
   ran clean. The times you sent have hir at 1.16x the interpreter on every program and the hook-free session at
   2.3x - taken with `PAAL_DIAG='comments,attr_misses,dump=asm'`, which sends every compile through the asm text;
   I think the programs had not finished compiling when they were timed, and cannot tell from here. Section 10.

## 1. The entry

The direct entry is called as

    entry(tstate, the caller's frame, window, arguments, thread id, the code's state)
        -> the result | NULL | NOT_TAKEN

and is generated code: `paal/hir/lowering/entries.py` makes it once for the process, the first time a compile wants
it. A code's state points at it (`PaalCodeState.direct`, set by `_rt.set_direct_entry` once hir's code for it is
attached) where the code is one it can enter; what is the code's own - its frame's size, how many locals, how many
of them are the arguments, where its bytecode and its monitoring table are - it reads off the state it is handed.

**What it asks**, each a load and a compare, before it has touched anything - any "no" and it returns `NOT_TAKEN`,
and the caller makes the call as it did before:

- the code's state is READY and has code attached (the address is read once, here: it is what the entry runs);
- no recompile is being counted for it (`tier_up_at`: a counted call is the runtime's);
- the state's generation is the live session's (`paal_rt_live_generation`, a word of the runtime's that is 0 when
  nothing is installed - and in a session with `call_stats`, which counts every call);
- nothing watches this code's own events: its monitoring table, where it has one, read as
  `paal_rt_local_monitors_active` reads it;
- this thread's copy of the bytecode exists (the main thread's is the code's own; another's is looked up in the
  code's table, and where it has not been made yet the call is the runtime's, which makes it);
- there is room: on the data stack - and the frame would not be the first of its chunk, whose going gives the
  chunk back -, on the machine stack, in the Python depth.

**What it does then** is `paal_rt_call_py`'s push and `paal_rt_run_native`'s body, in their order: the frame's
fields stored, the arguments moved (each reference moved, not copied), the other locals emptied, the window taken
off the caller's stack, the frame linked, the depth counted, the code called; the depth given back. A result that
is the deopt sentinel is the runtime's (`paal_hir_direct_deopt`: the interpreter finishes the frame and owns it).
Anything else - NULL included - and the frame comes off the thread and is cleared: in line where nothing made a
frame object of it and it is as deep as a returning function leaves it (the locals closed last to first, then the
function, the data stack's top put back), through `paal_hir_direct_leave` otherwise.

**Two things differ from the sketch in docs/72 section 7:**

- *What watches is split.* Whether the interpreter as a whole is being monitored is the **caller's** question,
  asked at the call as the trust rule you agreed to: the eval breaker is still the word it was when the caller was
  entered, so nothing is pending and the instrumentation version has not moved. The callee's own events are the
  **entry's** question.
- *Teardown in line.* The first cut left it to the runtime: 53 instructions a call, of 162.

Not entered this way: a generator's or coroutine's code (its call makes the generator), code that is not a
function's own, code whose arguments are not simply its first locals (`*args`, `**kwargs`, keyword-only). And the
word is left empty while a recompile is armed for the code, and for code made to run with its events watched.

A thread with the JIT switched off (`_rt.set_thread_disabled`: the compile threads) never reaches the entry: it
never enters compiled code, and a direct call is made from compiled code.

### It was an entry a function first

Through ae07f98 every function hir compiled got an entry of its own: the same thing with the code's facts as
constants and straight lines where the one entry has loops, written into the function's allocation after its
code. That is what the instruction counts of sections 4 and 5, the full soaks and the arm64 run of section 8 are
of. It cost memory - 885 bytes an entry on http_ping, 852 on sql_render, 8.2% and 17.0% of the bytes of hir's code
there (`x/hirentries.py`, at fa3f994) - and a request executed from a fifth more code:

| http_ping, one request (`x/hirfoot.py http_ping hir direct`, at 2bc68a9) | hir | hir, an entry a function |
|---|---|---|
| instructions | 932,023 | 908,295 |
| distinct 64-byte lines executed | 13,114 | 15,640 |
| ... of generated code | 9,702 | 12,236 |
| distinct 4 KB pages | 721 | 809 |

When the time came out worse (section 11) that table looked like the reason, and one entry for the process is
what I built to test it. It is not the reason: the one entry times the same. It stays because it is none of the
bytes, nothing to assemble per compile, and 36 instructions a call more than an entry of the function's own (389
against 353 for `function`; 437 through the runtime).

## 2. The call site

**`CallKnown`** - the site has settled on one function, and the arguments are exactly the parameters. Before the
runtime's `paal_call_known`: one load of the code state's `direct` word (zero: not to be entered this way), the
eval breaker compared with the caller's entry word, the function's vectorcall compared with the one every function
is made with and the one this runtime gives it in a session with no hook (`PyFunction_SetVectorcall` is honoured),
the call - with the code's state, a constant here. `NOT_TAKEN` goes on to `paal_call_known`.

**`Call`** - what is called is not known when the caller is compiled. Asked in line: is it a function; its code's
runtime state, found as `paal_rt_find_code_state` finds it (the code's extras, the runtime's index, three loads);
its `direct` word; whether the arguments given - the self slot counted as it is found - are exactly the parameters
(`exact_args`, a field the state already had). Then as above. Seventeen instructions where it declines.

This was a stub first: generated code in `paal_call_py`'s place, the same arguments and contract, which did the
lookup and called the entry or the runtime's function. It took calls - `paal_rt_call_py` went from 26,937
instructions to 10,691 on marshal and from 10,897 to 4,943 on http_ping - and bought nothing: a call level more
where it took the call (a megamorphic call 50 instructions cheaper where in line it is 85), and forty-odd
instructions more where it declined, which on sql_render is most of the time. In line, marshal is 1.3% better than
without it and http_ping 0.4%; sql_render is unchanged.

The pointer loads at these sites and in the entry are plain loads, where the runtime's own code uses acquire
loads: what is read *through* a pointer is at least as new as the pointer on amd64 and on arm64 (the stores are
release stores; the address dependency orders the reads).

## 3. A generator's step

`for x in g` with `g` a generator went `paal_for_iter` -> `paal_rt_gen_resume`: 25 and 153 instructions of the
runtime around the generator's own. With the switch on, a loop **that the profile has seen made over a generator**
calls a stub instead (`_for_iter_stub`, one for the process, never freed): is it a generator, suspended or not yet
started; its code's state, found through the frame's code; READY, attached, nothing counted, the live session's,
nothing watching the code or the interpreter, nothing pending, room on the machine stack and in the depth, the
frame on this thread's copy of the bytecode - then ceval's `FOR_ITER_GEN` in line: None pushed, the generator's
exception state linked in, the generator running, the frame linked, the code called; and for a yield the rest of
`YIELD_VALUE`. Anything else the code came back with - its end, an exception, the sentinel - is the runtime's
(`paal_hir_gen_ended`). Any "no" before anything is touched is `paal_for_iter`, called with what the stub was
called with.

Two things had to be added for it:

- **The first tier records `GET_ITER`'s operand** (`paal/feedback.py`'s `INSTRUMENTED_OPS`): nothing was known at
  a loop of what it was made over. `ForIter.generator` is the lifter's reading of it, at the nearest `GET_ITER`
  before the `FOR_ITER`. A stub called for something that is not a generator costs a few dozen instructions over
  the runtime's function alone - a loop over `d.items()` or `enumerate(xs)` must not pay that, and with the flag
  it does not.
- **`FOR_ITER` is still the baseline's lowering** inside hir. It calls the runtime's step by its name among the
  compile's helpers, and for the one instruction the stub goes by that name (`mirlowering.py`, at `ForIter`). That
  is a debt, said there: it goes when hir lowers `FOR_ITER` itself.

No quiescent state is reported by the stub, where the runtime's resume reports one each time: the loop the step
belongs to reports them as every loop of generated code does.

**Not done: `SEND`** - `await`, `yield from`. That is where asyncio's cost is (docs/76), and it is not reached by
this: a coroutine awaited from compiled code still goes through `paal_rt_gen_resume`, and a task stepped by
`_asyncio` comes from C.

## 4. What a call costs now

`./python x/callcost.py function poly gen` (the table at the top), and where the instructions are,
`./python x/callcost.py --where function` - here with an entry a function (at 2bc68a9: 353 for the call):

| `function`, one iteration | hir | hir, direct entries |
|---|---|---|
| generated code | 282 | 411 |
| `paal_rt_eval_pushed_frame_known` | 137 | - |
| `paal_call_known` | 77 | - |
| the callee's own helper, the list's free | 55 | 55 |
| | 552 | 468 |

214 instructions of the runtime became 129 of generated code. docs/72 counted 221 for a frame through the runtime
and called it structural; the structure was two things, and this took out the smaller: **the questions and the
dispatch are about 85 of the 221, and the frame is the rest** - its fields, the arguments, the depth and the two
stacks, the link and the unlink, the references it closes. A frame that is made costs about 130 instructions
however it is made. The interpreter's own call is 492 here and its generator step 290 - **a generator's step is
still cheaper in the interpreter than in compiled code** (320), which is the generator's own code (its yield, its
store through a helper), not the resume.

So the next instruction saved on a call is not in how the frame is reached. It is in not making it (the splice:
`x/callcost.py method` is 135 against 437) or in making less of it.

And an instruction saved is not time saved: section 11.

## 5. The real programs

`./python x/hirdiff.py <program> 16 hir direct`, and for everything outside generated code by function
`./python x/hirdiff.py --one <program> direct` - instructions, with an entry a function (at ae07f98). One request:
http_ping 926,811 -> 901,784 (0.973x), marshal 496,136 -> 487,033 (0.982x), json_stream 14,871,373 -> 14,591,841
(0.981x), sql_render 1,701,061 -> 1,677,029 (0.986x). The runtime's functions that make a frame:

| instructions in one request, hir -> hir with direct entries | http_ping | marshal | sql_render |
|---|---|---|---|
| the request | 943,787 -> 894,539 | 498,564 -> 486,189 | 1,706,161 -> 1,678,460 |
| `paal_rt_eval_pushed_frame_known` | 59,797 -> 9,742 | 11,156 -> 2,203 | 78,563 -> 12,833 |
| `paal_call_known` | 28,692 -> 1,182 | 5,417 -> 384 | 30,694 -> 2,762 |
| `paal_rt_call_py` | 10,897 -> 4,943 | 26,916 -> 10,691 | 112,337, the same |
| `paal_rt_gen_resume` | 1,826 -> 914 | 0 | 12,639 -> 4,109 |
| `paal_for_iter` | 1,231 -> 1,057 | 1,000, the same | 5,795 -> 4,243 |
| and unchanged by this: | | | |
| `paal_call_py` | 21,449 | 12,182 | 38,843 |
| `paal_rt_eval_pushed_frame` | 15,120 | 5,416 | 81,265 |
| `paal_call_function_ex` | 228 | 516 | 20,462 |
| `paal_call_class` | 13,566 | 3,040 | 2,828 |
| `paal_call_function_direct` | 8,332 | 5,988 | 10,309 |
| `paal_call_known_defaults` | 3,526 | 1,705 | 287 |

What these say:

- **The known calls went**: five sixths of `paal_rt_eval_pushed_frame_known` on all three. What still comes
  through it is a known function called with fewer arguments than parameters (`paal_call_known_defaults`), and a
  property's getter.
- **The callee found at the call takes about half of what reaches `paal_rt_call_py`** on http_ping and marshal -
  and none on sql_render.
- **sql_render's calls are not this kind.** A sixth of its request (263,000 instructions) is in the general call
  path, unchanged: its hot functions are dispatch wrappers - `Method._build_dispatch_func.<locals>.__call__`,
  `Dispatcher.dispatch`, `singledispatch.<locals>.wrapper` - that take `*args, **kwargs` and pass them on with
  `CALL_FUNCTION_EX`. Their cost is binding arguments, and no entry that takes exactly the parameters is for them.
- **http_ping's next is the class call**: `paal_call_class` and the frame of the `__init__` behind it.
- **The ratios are good to a per cent on http_ping and to a fifth of one on sql_render.** Over this block's runs
  of one tree the hir column on http_ping was between 926,811 and 947,449 and the direct column between 894,539
  and 901,784; sql_render's hir column between 1,701,061 and 1,709,648. The table at the top is one run of
  `x/hirdiff.py` for each program (0.973 for http_ping); this one is another (0.948).

**One thing in these I cannot explain.** With direct entries http_ping makes far fewer slow reference-count
operations - the ones on an object that is not the running thread's (`paal_try_incref_compare_strong` 5,960 ->
980, `_Py_DecRefSharedDebug` 2,758 -> 546, `paal_close_shared_quiet` 1,080 -> 192; the first of three runs had 160
for the first). About a per cent of the request, in the right direction, in every run. The first of those is
called from hir's counted loads (`LoadField`, `ReadGlobal`) when what they load is not this thread's or has had
its counts merged. I had two guesses and `x/hirowners.py` says both are wrong: the set of objects with merged
counts is the same with and without direct entries, and the functions with merged counts are not the functions
that were compiled (277 of each on http_ping; one is both). What the tool does show is a thing worth knowing on
its own: a collection made after the compile threads have stopped merges the counts of everything they allocated
- about 30,000 objects, the compiler's own, because a compile thread is what imports the compiler.

## 6. The virtual-timer test

`paal/tests/test_jit_threads_take_no_signals.py::test_a_virtual_timer_never_fires_after_its_handler_disarmed_it`
passed alone and failed about every other run beside `test_compile_workers.py` at `-n 4`, since before docs/79.
The failure is always the same one: `(round, 5, [4])` - a call of the handler that *began* after the handler had
disarmed the timer and returned.

**Signal delivery is not broken.** The JIT's threads take no signals (docs/72), and that still holds; the test
before this one in the file checks it. What the timer test assumes on top is that *only the main thread* takes
them:

- `ITIMER_VIRTUAL` counts the whole process's CPU time, and the kernel hands an expiry to the thread that was
  running when it noticed - if that thread takes the signal. A compile thread does not, so the kernel picks
  another thread that does.
- With the main thread the only candidate, the expiry is pending for the main thread before the disarming
  `setitimer` call returns; its C handler runs on the way out of that call; ceval - and generated code, which
  looks at the eval breaker after a call since docs/72 - runs the Python handler right there, inside the
  disarming handler, before the count goes up. That is the case the test's comment describes, and it holds.
- With **another** thread that takes signals, the kernel may hand the expiry to that one. It is asleep; its C
  handler runs when it has been woken, which is whenever - after the Python handler disarmed the timer, counted,
  and returned. The Python handler then runs for a signal that was generated before the disarming and noted after
  it: a late call.

A pytest-xdist worker is such a process: it has execnet's thread, and that thread takes `SIGVTALRM` (read off
`/proc/self/task/*/status`: two threads, both with the signal unblocked, where plain pytest has one). And the
neighbour mattered only as load: the late call wants the main thread descheduled at the wrong moment.

The same thing with **no JIT at all** - `x/sigthreads.py`: plain CPython, a busy thread that blocks every signal
as a compile thread does, and with `idle` a sleeping thread that takes them. Six at once:

    for i in 1 2 3 4 5 6; do ./python x/sigthreads.py idle & done; wait   # late calls in 7 of 12 processes
    for i in 1 2 3 4 5 6; do ./python x/sigthreads.py & done; wait        # in 0 of 12

So this is CPython's behaviour in a process with a thread that takes signals, and a compile thread is a way to
meet it in a program that had no busy thread before - which is why docs/72 blocked signals in the compile threads,
and that is all the JIT can do about it. Nothing traumatic, nothing to remedy in the runtime.

**The fix is the test's**: its scenario runs in a process of its own (the program's thread and `paal-jit`, and it
asserts those are the threads), with the suite's engine options handed over. Beside `test_compile_workers.py` at
`-n 4` since: 18 runs, the timer test failed in none.

**A second flake came out of the same runs**, in the neighbour: `test_compile_workers.py` counted worker processes
with `pgrep -f paal.mir.worker` - every paal process's on the machine - and failed whenever another test process
or a soak started or ended a session meanwhile. It counts its own process's children now (`pgrep -P`).

## 7. What I got wrong

1. **A branch on a pointer, again.** The entry's "nothing made a frame object of this frame" was `jnz` on the
   loaded pointer. `jnz` tests the lower half of the word (the lesson of the deferred locals 32-63): a frame
   object at an address whose lower 32 bits are zero would have been taken for none, and its frame cleared in
   line under it. It was in f422b21 - committed, switched off - for an hour; I found it writing the same test a
   second time. It is a compare now, and so are the three at the call site, where the mistake only cost a slow
   path. Nothing would have caught it: no test can place a frame object at such an address.
2. **"No monitoring table" is not "nothing watches".** The entry asked that the code have no table. In a session
   with no hook every code that has ever started has one - paal's own counting is a monitoring tool - so there no
   call was ever entered directly, and every one paid for the attempt. Found by reading the runtime's own test
   again, not by a test; `test_unknown_callees_and_generators_are_entered_directly...` now steps a hookless session
   and asserts which functions ran.
3. **The stub for calls** (section 2): built, measured at nothing, replaced.
4. **I took sql_render's general calls for the lever.** 253,000 instructions in the runtime's call functions
   looked like what a callee found at the call would take out. It took out none: they are `*args, **kwargs`
   wrappers. The per-function listing would have said so before I built anything.
5. **Measuring under load.** `x/callcost.py` reported `function` at 527 / 520 (hir / direct) once, from a snapshot,
   while six suites and two soaks ran; the same tree gives 552 / 468 every other time. The tools wait for the
   compile queue to drain and count rounds with no new compile - and when compiles take seconds, a round can pass
   with one still to come. Instruction counts do not depend on load; whether the process had settled does.
6. **I took the instruction count for the result.** For three and a half hours every decision here - teardown in
   line, the stub out and the lookup in, the order of the next steps - was made on instructions stepped, and the
   time was measured last, when the soaks had freed the machine. It says the opposite on the program that gained
   most. docs/70 had already found that instructions and time part ways on real code; the rule from here is
   yours: time on an idle machine, and the code a request executes from, before a change to generated code is
   called better.
7. **... and then explained the time with the first number that fitted.** A fifth more cache lines looked like
   the reason; it took one more hour to build the entry that has none of them and find the time unchanged.
8. **Two writers, and a kill that missed.** A pattern on the snapshot's path did not match processes started with
   a relative script path; a stale `callcost.py` wrote into the same file as the new one for twenty minutes. I
   select by pid now where I have it.

## 8. What was run

On ae07f98 (the entry, the call sites, the stub, the timer test), from a detached worktree, the machine loaded:

| | |
|---|---|
| the whole tree, `pytest paal -n 10` | 3,514 passed, 169 skipped, 8 xfailed |
| hir's tests, `--direct-entries` | 290 passed |
| ... `--direct-entries --hir-refs 8` | 290 passed |
| ... `--direct-entries --hookless` | 282 passed, 8 failed - as with `--hookless` alone: below |
| the built-in suite, `--engine hir --direct-entries` | 426 passed, 235 skipped |
| ... `--engine hir --direct-entries --hookless` | 405 passed, 256 skipped |
| ... `--engine hir` | 426 passed, 235 skipped |
| quick soak, `--engine hir --direct-entries` | 24 modules, 0 differing (1 known) |
| ... `--engine hir --direct-entries --hookless` | 24 modules, 0 differing (1 known) |
| ... the built-in engine | 24 modules, 0 differing (1 known) |
| ... `--engine hir` | 24 modules, 0 differing (1 known) |
| full soak, `--full --engine hir --direct-entries` | 110 modules, 0 differing (2 known), 27.8 min |
| ... `--full --engine hir --direct-entries --hookless` | 110 modules, 0 differing (1 known), 19.4 min |
| arm64, emulated: direct-entry, call and generator tests with `--direct-entries` | 47 passed, 1 skipped (the stepped test: nothing to trace with under emulation), 25 minutes |
| `_rt` with `-U__linux__ -fsyntax-only -Wall -Wextra -Werror` | clean |

On the last tree with code in it (2c6997a: the conventions module of section 9, the worker-count fix): the whole
tree 3,514 passed, 169 skipped, 8 xfailed; hir's tests with `--direct-entries` 290 passed; quick soak with
`--engine hir --direct-entries` 24 modules, 0 differing (1 known).

The one entry for the process (2f74c0e) has been through less: hir's tests with `--direct-entries`
290 passed; the built-in suite with `--engine hir --direct-entries` 427 passed, 234 skipped; the quick soak with
`--engine hir --direct-entries` 24 modules, 0 differing (1 known); `_rt` syntax-checked without `__linux__`. No
full soak and no arm64 run of it yet.

Found and left:

- **hir's own tests with every session forced hookless** (`paal/hir/tests --hookless`) is a run I had not made
  before this block - the hookless runs were of the built-in suite and of `test_hookless.py`. Eight fail, and the
  same ones fail on the same tree without direct entries: two of `test_hookless.py` that install with the hook and
  then without, and cannot both ways; `test_resumed_bodies.py`'s
  `test_the_callers_code_goes_on_and_what_the_body_did_is_done_once`,
  `test_a_property_read_is_spliced_and_seen_when_the_class_changes`,
  `test_what_a_store_in_a_body_replaces_is_given_up_after_the_body_in_the_caller` (and once
  `test_a_store_in_a_body_is_one_instruction...`); `test_stores.py`'s `[clear]` and
  `test_a_cache_cleared_whether_or_not_it_was_filled_makes_no_exception`. I have not read why: spliced bodies with
  no hook are the common thread.
- `paal/hir/tests/test_generators.py::test_a_coroutine_under_asyncio_runs_compiled` **fails with `--hookless`**
  when run by itself, on f422b21 as on the last tree: the coroutine stays at the first tier. With no hook a
  coroutine resumed by `_asyncio` is never entered through anything that counts it.
- `paal/hir/tests/test_stores.py::test_the_instruction_is_the_engines_own[clear]` also failed once in six runs
  with the hook, under the heaviest load, and passes alone: a shape assertion that depends on the profile being
  complete when the compile is made.
- `paal/tests/test_late_retier.py::test_idle_waits_for_what_is_owed` failed once under `--engine hir
  --direct-entries` (idle, then not idle a statement later), passed in the two runs after and alone three times.

Not run: macOS. Not run: `x/asyncbench.py` - nothing here reaches it.

## 9. hir and the baseline

`paal/hir/tests/test_independence.py` listed ten names imported from `paal.baseline`. Five were what any code
lowered into one function must agree on - the labels of its two error exits, the deopt sentinel, the period of a
loop's full periodic check, the size of a direct C call's argument vector - read out of the baseline's lowering.
They are `paal/cpy/conventions.py` now; the baseline's lowering and the call-site planner (which had a copy of one)
read them from there. Five are left, and they are the two real things: **the planner** (`codegen.codegen`,
`SitePlans`, `PlansTaken`) and **the embedded lowering** (`lowering._Lowering`, and `SitePlans` again).

This block also added to the second, not only took from it: the generator stub rides the baseline's `FOR_ITER`
(section 3). docs/79 section 4 is still the list of what `_Host` lowers; `FOR_ITER` should be the first of it to
go, because it now has two reasons.

## 10. For you

**The switch stays off, though the M4 has said yes.** You wrote that the tests pass there with `--direct-entries`
and that the soak ran clean; that was the condition we agreed for turning it on. Since then the time came in, and
you have agreed that time decides: on amd64 http_ping is five per cent slower with it. So it is off, and the first
thing I do next is find out why.

**What I know about the why:**

- It is not per-function bytes (the one entry times the same) and not an effect of which column runs first (both
  orders, section 11).
- It is 23 to 29 ns a direct call: 0.32 to 0.41 ms on a call of the workload, which makes thirty requests of about
  465 direct calls each. The call *saves* about 85 instructions. So the direct path loses something like a
  hundred cycles a call that instructions do not show - several mispredicted branches' worth, or several cache
  misses - and I have not found a place in it that could: the entry's branches are the runtime's, its loads and
  stores are the runtime's, and with an entry a function even its indirect calls each have one target.
- The runtime's path does nothing for a plain call that the entry leaves out (read again, section 1's list
  against `paal_rt_call_py` and `paal_rt_run_native`).
- This container lets a process count its own events (`perf_event_paranoid` is 0): cycles, branch misses, L1i and
  iTLB misses around the timed call, with and without, is an hour's work and the right first hour.

**The M4 times you sent** (hir at 1.16x the interpreter on all four, no hook at 2.26x and 2.32x; the built-in
tier 0.75x to 1.10x) are nothing like amd64's, and were taken under `PAAL_DIAG='comments,attr_misses,dump=asm'`.
`dump=asm` sends every compile through the asm text, so the compile threads are several times slower, and the
bench waits a fixed time before it measures: a hook-free session at 2.3x is what a program still mostly
interpreted under paal's own monitoring looks like. Please run it again with no `PAAL_DIAG`, on the current tree:

    ./python x/hirbench.py real --columns 'ceval,opto,hir,hir direct'

If hir is still above the interpreter there, that is a bigger matter than anything in this document, and it goes
first. In the meantime I will count instructions on arm64 under emulation, hir against the built-in tier, to see
whether hir's code is the problem there.

**Then, as you agreed** (all seven of my defaults): the counting version compiled on demand; the class call with
its `__init__` entered directly, and defaults left out; `FOR_ITER` lowered by hir and more of the baseline out of
it; `SEND`; a design, on paper only, for the `*args, **kwargs` wrappers that are a sixth of sql_render; the eight
tests that fail with every session hook-free, fixed where that is straightforward and written up where not.

## 11. Timings

`./python x/hirbench.py real` - the least of several rounds of one call of each workload, each column a process of
its own, the machine idle, the interpreter built with PGO and LTO. Milliseconds.

| | interpreter | built-in | hir | hir, direct entries | hir, no hook |
|---|---|---|---|---|---|
| http_ping | 9.63 | 7.78 | 7.11 | 7.47 | 7.49 |
| marshal | 4.80 | (5.90) | 3.21 | 3.19 | 3.27 |
| json_stream | 6.26 | 4.94 | 4.51 | 4.54 | 4.98 |
| sql_render | 5.13 | 4.20 | 4.08 | 4.10 | 4.19 |

That run had an entry a function (2bc68a9). The built-in tier's marshal is not what it is (3.28 in docs/79); I did
not look.

http_ping and sql_render again, `./python x/hirbench.py real http_ping sql_render --columns 'ceval,hir,hir
direct'` and with the last two the other way round:

| | hir | hir, direct entries | |
|---|---|---|---|
| http_ping, an entry a function | 6.88 | 7.54 | +9.6% |
| http_ping, one entry, hir timed first | 6.83 | 7.24 | +5.9% |
| http_ping, one entry, direct entries timed first (suites running beside it) | 6.93 | 7.27 | +4.9% |
| http_ping, one entry, direct entries timed first | 6.97 | 7.29 | +4.5% |
| sql_render, an entry a function | 4.27 | 4.10 | -3.9% |
| sql_render, one entry, direct entries timed first (suites running beside it) | 4.13 | 4.19 | +1.4% |

hir's own http_ping moves between 6.83 and 7.11 across these runs; the difference to direct entries is on the
same side in all five.
