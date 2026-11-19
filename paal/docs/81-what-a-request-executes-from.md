# 81 - What a request executes from

2026-11-19, the nine hours after docs/80, on your "I'll take all your listed default answers": find where direct
entries lose their time, then the order we agreed.

Times are `x/hirvary.py` and `x/hirbench.py real` on the idle container - which is a Zen 2, a Threadripper 3960X,
so "your Zen 2" has been under my hands all along. Milliseconds a call of the workload; each number a process of
its own. Two processes of one configuration differ by 2.7% in the pairs of sections 1 to 6 and by 4.5% in one of
section 10's: where a table has two processes a side, a difference under three per cent is not one, and the
changes that claim less than that (section 10's) were timed six processes a side.

## The short version

| ms a call (`./python x/hirbench.py real`, at 5924346; idle machine, one process a column) | interpreter | built-in tier | hir | hir, direct entries | hir, no hook |
|---|---|---|---|---|---|
| http_ping | 9.28 | 7.76 (0.84x) | **6.84 (0.74x)** | 6.66 (0.72x) | 7.09 (0.76x) |
| marshal | 4.86 | 3.23 (0.66x) | **3.07 (0.63x)** | 3.00 (0.62x) | 3.22 (0.66x) |
| json_stream | 6.19 | 4.85 (0.78x) | **4.48 (0.72x)** | 4.37 (0.71x) | 4.83 (0.78x) |
| sql_render | 5.12 | 4.10 (0.80x) | **3.99 (0.78x)** | 3.98 (0.78x) | 4.14 (0.81x) |

(The interpreter is the PGO and LTO build. One process a column is good to two or three per cent - docs/80's
table had hir at 0.74 / 0.67 / 0.72 / 0.80 - so this table says where things stand, not what this block's
changes are worth; those were timed against their own "before", six processes a side, and are in the list below.
marshal's built-in and hir columns were still compiling when they were timed.)

1. **Where direct entries lost their time: at the call sites** (section 1). The questions asked in line at every
   site made a request execute from 833 more cache lines of generated code. With every question inside two
   shared entries, standing in the runtime functions' places, direct entries were level with hir without them
   (+0.9%, +2.1%, -1.4% on three programs, two processes a side), and on the code as it ends the block they are
   **about one per cent ahead** on three (medians of six a side: section 1's last table) - at the edge of what
   six processes can show, and for 230 bytes of machine stack a call where hir has under 160 (section 13).
   Not enough to turn them on: **the switch stays off.**
2. **The finding of the block** (section 2): on the real programs hir executes about **one instruction a
   cycle**, and what a request pays for is the generated code it *passes through* - three quarters of the lines
   it executes from, under a quarter of its instructions. Rated from the experiments: some **fifty cycles a
   64-byte line** of generated code, **a third of a cycle an instruction**. That rule then predicted two things
   it was not made from: hir's lead over the built-in tier, and item 3.
3. **A map in lines, and the first thing on it** (section 10). `x/hirlines.py` says which instructions of hir's
   graph the lines are. Giving a reference up was the largest; laid out so that the common close falls straight
   through and into what follows - no question it asks changed - **http_ping is 6.5% faster, marshal 4%,
   sql_render 2%** (medians of six processes, two steps). The rest of the map is the next block's list: the embedded
   lowering is a fifth of the lines (a property read is 470 bytes at each place), guards a sixth, calls an
   eighth - and a settled program never leaves for the interpreter (`x/hirleaves.py`).
4. **hir lowers `FOR_ITER` and the back-edge's check itself** (sections 4, 11): one path a loop, by what the loop
   is over. 1 to 2% on the three programs, and the built-in tier's hooks into hir's lowering are gone. Five names
   of the built-in tier's are still imported: its planner, and its lowering of every generic instruction.
5. **The counting version, compiled on demand** (section 5), is built and tested. On the four real programs it
   has kept nothing: every storm at a spliced body there was a splice that was wrong.
6. **Hook-free sessions were losing every splice of a compiled function** (section 6): the guard compared a
   version that a hook-free session clears. Fixed - five of the eight hook-free failures were this - and the time
   did not move: all of splicing is worth 0.6 to 2% on these programs. Hook-free hir is still 4 to 8% behind
   (the table), and I do not know why.
7. **The M4 is not explained** (section 7). Not the diagnostics (my first answer; wrong), not the amount of arm64
   code, not arm64 Linux. I need the rerun in section 14.
8. **Measuring** (section 3): no counters in this container; `x/hirvary.py --jobs 6 --repeat 6` times variants six
   processes each, pinned, in the time two took before - two were too few to see 3%; `x/hirperf.py` is written
   for your machine.
9. **On paper** (section 9): calls that pass `*args, **kwargs` on - a sixth of sql_render - as a splice that
   never makes the tuple or the dict. For your yes or no.
10. **Not done** (section 12): the class call entered directly, defaults left out, `SEND`. Ten things I got
    wrong are section 8.

## 1. Where direct entries lost their time: at the call sites

docs/80 ended with direct entries 5% slower on http_ping for 2.5% fewer instructions, cause unknown, and one wrong
guess behind it (the entry's bytes). It was the **call sites**.

The form docs/80 timed asked its questions in line at each site: the entry's word loaded and tested, the eval
breaker compared, the function's vectorcall compared, at a site that does not know its callee the code's state
looked up through the code, then the call, then a second arm for the entry's "not taken". Twenty to thirty-five
instructions at every call site. One request then executed from 833 more cache lines of generated code - with the
entry itself a single shared one:

| http_ping, one request (`x/hirfoot.py http_ping hir direct`, at 2f74c0e) | hir | hir, direct entries, questions at the site |
|---|---|---|
| instructions | 928,317 | 917,298 |
| distinct 64-byte lines executed | 13,081 | 13,930 |
| ... of generated code | 9,702 | 10,535 |
| distinct 4 KB pages | 723 | 761 |

So the entry now stands **in the runtime function's place**: it has `paal_call_known`'s arguments and contract
(or `paal_call_py`'s, where the site knows nothing of what it calls) plus the thread's id, asks everything
itself, and is that runtime function - called with what it was called with - for whatever it does not take. A
site is the one call it was, to another address, with one argument more (a6100e7). And the time:

| ms a call, without / with direct entries | questions at the site (docs/80) | questions in the entry |
|---|---|---|
| http_ping | 6.83 / 7.24, 6.97 / 7.29: **+5%** | 6.69 / 6.80, 6.87 / 6.89: +0.9% |
| sql_render | (4.13 / 4.19) | 4.10 / 4.18, 4.07 / 4.17: **+2.1%** |
| marshal | | 3.28 / 3.25, 3.30 / 3.25: -1.4% |

(`./python x/hirvary.py http_ping,sql_render,marshal as-is= direct=install:direct_entries=True as-is-again=
direct-again=install:direct_entries=True`.) Level on http_ping, a little better on marshal, a little worse on
sql_render - whose calls are mostly the kind the entry looks at and hands back (docs/80 section 5). **Not a win;
the switch stays off.**

Timed again at the end of the block, on the code with section 10's close in it, six processes a side
(`./python x/hirvary.py http_ping,marshal,json_stream --jobs 6 --repeat 6 hir= direct=install:direct_entries=True`):

| ms a call: median of six (least - most) | hir | hir, direct entries | |
|---|---|---|---|
| http_ping | 6.950 (6.864 - 7.100) | 6.888 (6.847 - 6.937) | -0.9% |
| marshal | 3.278 (3.223 - 3.329) | 3.228 (3.189 - 3.287) | -1.5% |
| json_stream | 4.578 (4.532 - 4.636) | 4.531 (4.443 - 4.583) | -1.0% |

One per cent, the same way on three programs - which is about what a median of six is good for, so I read it as
"no longer behind, perhaps a little ahead", and the single-process table at the top (2.7%, 2.3%, 2.5% ahead) as
one lucky process a column. It is the direction section 2 would predict as the code around a call shrinks. The
switch stays off all the same: a per cent does not pay for a second way into every function, and it costs
machine stack (section 13). What direct entries are now is harmless, and the one thing they taught is worth
more than they would have been:

## 2. What a request executes from

**hir runs http_ping at about one instruction a cycle.** One request is 928,000 instructions and 0.228 ms (6.85 ms
for the thirty requests of a timed call) on a 4 GHz core: 920,000 cycles. The loops of `x/calltime.py` - the same
kind of code, a call of a tiny function, in a loop of 64 call sites - run at three and a half. So on the real
program two thirds of the time is not executing instructions; it is waiting for them, or for what they touch.

**Where the instructions come from** (`x/hirfoot.py http_ping hir`):

| http_ping, one request under hir | instructions | distinct 64-byte lines | instructions a line |
|---|---|---|---|
| the interpreter's own C (`python`) | 410,951 | 2,710 | 152 |
| paal's runtime (`_rt`) | 225,765 | 423 | 534 |
| generated code | 215,319 | 9,702 | 22 |
| the rest | 76,282 | 246 | |

Generated code is under a quarter of the instructions and three quarters of the lines: 606 KB of it executed
from, each line about twice, every request - on a machine with 32 KB of first-level instruction cache and 512 KB
of second-level cache a core. The runtime's functions are the opposite: 26 KB, always there.

That is what direct entries ran into. They moved work *out of* the runtime's 26 KB *into* generated code at every
site, and paid for 833 lines with 11,000 instructions. Rated by what happened - 5% of 920,000 cycles for 833
lines - **a cache line of generated code that a request passes through costs about fifty cycles; an instruction in
shared code costs a third of one.** A hundred and fifty to one. I would not lean on the exact number: it is one
experiment, and without counters (section 3) I cannot say how much of it is the instruction cache, the branch
predictor's tables or the data the code reads. But the direction has now been measured three ways:

| | instructions a request | lines | time |
|---|---|---|---|
| an entry a function, questions at the site (docs/80) | -2.5% | +19.3% | +5 to +10% |
| one entry, questions at the site | -1.2% | +6.5% | +5% |
| one entry, questions in it | about -1% | as hir | level |

The same two rates, applied to something they were not fitted to - hir against the built-in tier, one request of
http_ping each (`x/hirfoot.py http_ping`): the built-in tier executes 993,857 instructions from 14,863 lines
(252,036 of them generated code, over 11,485 lines), hir 928,317 from 13,081. That is 65,540 instructions and
1,782 lines apart: 22,000 cycles for the instructions and 89,000 for the lines, 12% of hir's request. Measured,
the built-in tier is 13% slower than hir on this program (7.76 ms against 6.84, the table at the top). Near enough that I
believe the direction - four fifths of hir's lead over the built-in tier is the code it does not pass through,
one fifth the instructions it does not execute - and no nearer than that.

**And it is not "smaller is always better."** The other experiment of this kind I ran went the other way: where
reference counts are taken in line (`INLINE_REFCOUNTS`, `x/hirvary.py`). hir takes them in line in every block
that is not cold; a call to the runtime's function instead is fewer bytes and more instructions.

| http_ping, ms a call | |
|---|---|
| in line in blocks not cold (as it is) | 6.854, 6.853 |
| in line everywhere | 7.097 (+3.5%) |
| nowhere: a call each | 7.109 (+3.7%) |
| in loops only (the built-in tier's policy) | 7.436 (+8.5%) |

A reference count is a dozen bytes on a path already being executed, thousands of times a request; a call site's
questions were a hundred bytes on a path of their own. What costs is **new lines**, not bytes.

**What I take from it, for everything after:**

- A change to generated code is rated by what a request executes *from* as well as what it executes
  (`x/hirfoot.py`, `x/hirvary.py --foot`), and timed. Your rule; this is why.
- Work that every site of a kind does the same way belongs in code those sites share - the runtime's, or
  generated once - unless it is a few bytes on the way. The splice is the exception that has to earn it: it puts
  a callee's body at each site (section 9's last paragraph).
- The interpreter's own C is 44% of hir's instructions on this program, the runtime's another 24%. docs/78's
  "typed share of bytecodes" does not see that; the next map of where time goes should be drawn in lines and
  cycles, on a machine with counters.

## 3. Measuring

- **Counters: there are none here.** `perf_event_open` is refused in this container (EPERM under its seccomp
  profile, whatever `perf_event_paranoid` says) and there is no `perf` binary. `x/hirperf.py PROGRAM` is written
  for a machine that has them - yours: it warms the program up under each engine, stops the compile threads,
  attaches `perf stat` to the thread for exactly N calls of the workload and prints, per call, cycles,
  instructions, branch misses, instruction-cache and instruction-TLB misses, data-cache and data-TLB misses,
  last-level misses, and the cycles the front and back ends stalled. I have run its driver and its handshake
  against a stand-in for `perf`, not against `perf`. **`./python x/hirperf.py http_ping` on your Zen 2 would settle
  what section 2 can only rate.**
- **`x/hirvary.py`**: the hir engine with module attributes or `install` arguments set otherwise, each variant
  timed in a process of its own, with `--foot` one request stepped as well. How every table above was made.
  `--repeat K --jobs N` (added at the end of the block, for section 10): K processes a variant, N at a time,
  each kept to the cores of one last-level cache of its own - this machine has eight, of three cores - with the
  variants taking turns in every slot, and the median of each variant's K beside them. Six processes a variant
  of three programs in the time two took one after another.
- **How far a time can be trusted.** Two processes of one configuration, minutes apart, idle machine: 6.854 and
  6.853 ms once; 6.692 and 6.874 another time (2.7%). The least of several rounds inside a process is steady;
  what differs is the process - what got compiled when. So: two processes a variant, and a difference inside
  the spread of either pair is none. (And nothing else running: the one pair I timed with suites beside it
  disagreed with every other.)
- **`x/hirbench.py` prints what each column's process ended with**: how long each workload took to settle,
  whether the JIT was still compiling when it was measured, the functions by kind, the hir engine's compiles,
  refusals and failures, the leaves to the interpreter. For tables from machines I cannot step on.
- **Thread-local storage, 6% of a request, and not ours.** The interpreter here is built `--enable-shared`, so
  every thread-local read inside `libpython` is a call of `__tls_get_addr`: 5.7 to 6.5% of the instructions of a
  request on the four programs, in `x/hirfoot.py`'s list of functions. All of its callers are the interpreter's
  own (`_Py_Dealloc`, the free lists, the type cache, critical sections, weak references); generated code and the
  runtime keep the thread state in a register and call it never. An interpreter linked statically does not pay
  it. Nothing to do here; it is in every column alike.
- **`x/calltime.py`**: calls timed in small loops (one callee; 64 callees of different shapes; callees found at
  the call; a method of 8 classes). There direct entries are 1 to 11% *faster*, as their instruction counts say:
  the loss only exists where the code is large. A microbenchmark cannot see what section 2 is about.

## 4. FOR_ITER is hir's own

The step of a loop was the last instruction of any weight still lowered by the built-in tier's lowering inside hir,
and since docs/80 it carried the generator stub by a trick with a helper's name. It is `paal/hir/lowering/loops.py`
now.

The built-in tier puts CPython's `FOR_ITER_LIST`, `_TUPLE` and `_RANGE` in line at **every** loop, one after the
other behind a chain of type tests, then the runtime's step: some 130 instructions of code a `for`, of which a
loop over a range executes the third part after failing the tests for the first two. hir knows what each loop is
made over - the first tier records `GET_ITER`'s operand since docs/80 - and emits **the one path for it** (a
list's, a tuple's, a range's in line; a generator's through the stub), with the runtime's step behind it for
anything else. A loop the profile says nothing of, or several things, has all three, as before. The three paths
are the built-in tier's, transcribed; the side path's protocol (pending locals written back before a step that may
run Python, the frame asked after when it returns) is the same, in hir's own terms.

| ms a call (`x/hirvary.py ... own= old=hir.lowering.mirlowering:OWN_FOR_ITER=False`, twice each) | the built-in tier's FOR_ITER | hir's own |
|---|---|---|
| http_ping | 6.952, 6.877 | 6.849, 6.814 |
| marshal | 3.309, 3.327 | 3.249, 3.237 |
| sql_render | 4.070, 4.200 | 4.035, 4.101 |

(`OWN_FOR_ITER` was a switch in the working tree while this was timed and went before the commit, e9673a1: no
commit has both forms, so this one table cannot be run again as it stands - the rule I broke is in
DEVELOPING.md. The close's switch, section 10, was committed for that reason.)

One stepped request each way says nothing either way - 939,103 instructions against 924,980, which is what
two warm-ups of one tree differ by on http_ping - but the code a request enters is smaller: 2,150 KB against
2,169 (`x/hirvary.py http_ping --foot ...`).

A per cent or two, on programs whose loops are not their business - and the direction section 2 predicts: fewer
lines for the same work.

`paal/hir/tests/test_loops.py`: each kind of loop as it is profiled, then handed every other kind of iterable (a
list, a tuple, a range, a range of large numbers, a dict, a set, bytes, the empty ones, a generator, an iterator
of its own class, one that raises, a map); a list that grows and one that shrinks under the loop; an iterator
that reads the loop's frame, and one that writes one of its locals; and the graph says which step it made.

## 5. The counting version, compiled on demand

*(Approved in docs/79 section 8: "That kind of thing's the whole reason we have a jit in the first place.")*

A body spliced into its caller has ways out (docs/79): a guard inside it misses, or it comes to an instruction it
has no form for, and the call's result is had another way. Each was counted like a leave of the caller's code, and
64 of them at a site took the splice back. But a count of ways out says nothing without the count of what did not
take them: a site that runs a million times and takes its way out one time in a thousand reaches 64 in a blink,
and was losing a splice that is right 999 times in 1,000.

So, at a storm whose sites are spliced bodies' ways out, the engine does not give the splice up. It makes the
caller **again, to count**: the same code, with one more instruction at each such site - an add to a word of the
compile's own (`ops.CountSite`, `SiteCounts`). That code runs for 256 calls of the function, or until its next
storm, whichever is first; then the engine reads the words and the function is made a third time, settled:

- more than one execution in four took the way out: the splice goes - the site is a call from now on (as before);
- fewer, of at least 64 executions: **the splice stays, for good, and its ways out are not counted any more**
  (`CalleeFrame.quiet`: the way out skips the runtime's count);
- too few executions to say: left as it was.

Settled code counts nothing: no counter at a site, and at a kept site not even the way out's. The cost of asking
is two compiles of one function, once in the life of a site.

`paal/hir/tests/test_resumed_bodies.py::test_a_way_out_seldom_taken_is_counted_once_and_the_splice_kept`: one call
in twenty takes the way out; after the storm the function has the site in its `quiet_sites`, is still spliced
there, carries no count - and three hundred more ways out leave its count of leaves where it was. The two tests
that were there (a way out taken every time ends the splice) pass unchanged: counted, and given up at the next
storm.

**On the real programs it has, so far, kept nothing** (`./python x/hirsites.py`):

| | functions hir compiled | sites spliced with a way out | counted once and kept | instructions given up to storms | storms |
|---|---|---|---|---|---|
| http_ping | 274 | 66 | 0 | 24 | 16 |
| marshal | 73 | 11 | 0 | 4 | 6 |
| json_stream | 81 | 3 | 0 | 2 | 2 |
| sql_render | 126 | 2 | 0 | 15 | 11 |

Every storm at a spliced body's way out on these four was a site that takes it more than one time in four: the
splice was wrong there and giving it up was right, as it was before. What was built is for the site that takes
its way out seldom and often enough to storm; the test has one, these programs have not shown one. It costs
nothing where it does not fire - settled code carries no counter - and I would not call it a result until a
program keeps a site with it.

## 6. A splice that survives its callee being compiled, with no hook

You agreed I should look at the eight tests of hir's that fail when every session is hook-free, fix what was
straightforward and write up the rest. Five of them were one bug, and it was not in the tests.

A body spliced in stands behind a guard that its function is as it was (`GuardFunction`): the function's version,
one compare. CPython clears a function's version when the function is given another vectorcall - and a hook-free
session gives **every compiled function** one; that is how compiled code is reached there (docs/74). So in a
hook-free session, from the moment a callee was compiled, every caller that had spliced it failed that guard at
every call and left for the interpreter - until the leaves came to a storm and the caller was made again with the
call a call. Every splice of a hot function, lost; and 64 leaves a caller on the way.

`paal/hir/tests/test_resumed_bodies.py` said so in the one way it could: with `--hookless`, leaves counted twice
over (`deopts == before + 29` was 59). The lazy-value test's second pass, over objects that all take the body's
quick way by then, left 29 more times at the call.

The guard now has **the form of its session** (`GuardFunction.own`, cfaed5b). With the hook it is the version,
one compare, as it was. In a hook-free session, where a version means nothing for a compiled function, it is what
the version stood for, asked directly and in line: the function's code and its defaults are the ones the body was
spliced from, and its vectorcall is this runtime's or CPython's own. A vectorcall of anyone else's still leaves:
`PyFunction_SetVectorcall` by an extension is honoured as before (`paal/tests/test_function_as_made.py`, which
failed for the hour I had the guard without that check). It took three tries (section 8).

**And the time did not move.** `x/hirbench.py real http_ping --columns 'ceval,hir,hir no hook'`: 7.16 ms with the
hook and 7.61 without, six per cent, where docs/80's run had 7.11 and 7.49, five. What the bug cost was its storms
and its recompiles; once those had happened the callers were settled with calls where the hook's sessions have
splices - and the difference between a call and a splice, on this program, is small (section 2 again; and the
experiment below). Hook-free hir's six per cent is somewhere else, and I have not found it.

**What splicing is worth, in time** (`x/hirvary.py ... as-is= nosplice=hir.lifting.lifter:_MAX_INLINE_DEPTH=0`, no
body spliced at all, two processes each):

| ms a call | as it is | nothing spliced | |
|---|---|---|---|
| http_ping | 6.879, 6.902 | 7.074, 6.987 | +2.0% |
| marshal | 3.323, 3.298 | 3.372, 3.323 | +1.1% |
| sql_render | 4.051, 4.048 | 4.071, 4.080 | +0.6% |

Half a per cent to two. Every body spliced into every caller - the work of docs/75 to docs/79, and the reason
the frame and its questions looked like the cost to remove - buys what hir's own `FOR_ITER` bought in an hour
(section 4). I do not think that says splicing is wrong: a spliced body is typed with its caller's knowledge, and
the built-in tier's version of it is part of why it beats the interpreter at all. It says the same thing section 2
says. On these programs, on this machine, the frames and the calls are not where the time is; two thirds of the
cycles are spent waiting, and nothing done since docs/75 has been aimed at that - because nothing here could see
it.

What is left of the eight, not looked into further: the two of `test_hookless.py` that install with the hook and
then without (they cannot both ways - not failures); and in `test_resumed_bodies.py`, when its tests run one after
another in one process hook-free, three whose counts of leaves come out *zero* - a second and later session's ways
out are not counted at all (`paal_hir_note_resume` finds no current state for the caller) - and one that then sees
a different site named. Those are about sessions following each other in one process, which only tests do. And
`test_generators.py::test_a_coroutine_under_asyncio_runs_compiled` (docs/80): a coroutine stepped by `_asyncio` is
never counted with no hook.

## 7. The M4

What you sent, taken under `PAAL_DIAG='comments,attr_misses,dump=asm'` on a checkout from before the
direct-entries column:

| ms | interpreter | built-in | hir | hir, no hook |
|---|---|---|---|---|
| http_ping | 3.78 | 2.85 (0.75x) | 4.38 (1.16x) | 8.56 (2.26x) |
| marshal | 1.71 | 1.71 (1.00x) | 1.97 (1.16x) | 3.95 (2.32x) |
| json_stream | 2.26 | 2.48 (1.10x) | 2.62 (1.16x) | 2.83 (1.25x) |
| sql_render | 1.83 | 1.92 (1.05x) | 1.98 (1.08x) | 2.10 (1.15x) |

Against this machine's 0.81 / 0.68 / 0.79 / 0.82 for the built-in tier and 0.74 / 0.67 / 0.72 / 0.80 for hir.
What I could find out from here:

- **It is not the diagnostics.** I ran the same `PAAL_DIAG` here: hir on http_ping 7.81 ms against 6.7 to 7.1
  without - ten or fifteen per cent, not sixty. My first answer to you was wrong.
- **It is not how much arm64 code there is.** `./python x/hirarch.py http_ping` compiles every function hir took
  for both architectures from the same feedback: arm64 is 1.11 times amd64's instructions and 0.93 times its
  bytes (13.6% of arm64's instructions are `movk`: constants put together a quarter at a time).
- **The hook-free column** has an explanation now (section 6): with every splice lost, and the storms that follow,
  hook-free hir was running the caller of every hot function through the interpreter half the time. That does not
  explain the column with the hook.
- **It is not arm64 as such.** marshal under emulation (`x/a64/run.sh <tree> --python x/hirbench.py real marshal
  --columns 'ceval,opto,hir'`, 40 minutes; qemu's time follows the instructions executed, near enough): the same
  69 functions compiled by hir as here, the same one refusal, 76,896 leaves to the interpreter against 71,385 -
  no guard that misses on arm64 only - and hir takes 0.62 of the interpreter's time against the built-in tier's
  0.66. (That interpreter is built without PGO: against a release one, about 0.96 and 1.02.) On arm64 Linux hir
  is ahead of the built-in tier, as it is here. And hir compiles under your `PAAL_DIAG` there too.

So what is left is macOS, or the M4 itself, or how that one run went - and one thing in the table points at the
last: hir is 1.16 times the interpreter on three programs of four, to the digit. Code that is all in one state -
the first tier's, which records as it runs - would look like that; four different programs compiled by hir would
not. The times say nothing about *what ran*; `x/hirbench.py` now does (section 3). **Please run, with no
`PAAL_DIAG`:**

    ./python x/hirbench.py real --columns 'ceval,opto,hir,hir no hook'

and send what it prints after the table: how long each program took to settle and whether the JIT was still
compiling when it was timed, the functions by kind, the hir engine's compiles, refusals and failures, and the
leaves to the interpreter. One of three things will show: hir compiling little there (failures, refusals - the
functions left to the first tier, which is slower than the interpreter); hir's code leaving all the time (a guard
that misses on arm64 only: the count of leaves will be ten times this machine's); or neither - and then it is the
code itself, and the next step is yours and mine together, with `xctrace` or whatever counts on that machine.

## 8. What I got wrong

1. **"It is the diagnostics" - said to you before measuring.** When your M4 times came I answered within the
   minute that `dump=asm` had probably left the programs half compiled. An hour later I ran the same `PAAL_DIAG`
   here: ten to fifteen per cent. The honest first answer was "I do not know yet".
2. **The stub was right and I took it out** (docs/80 section 2). The first form of the callee-found-at-the-call was
   generated code in the runtime function's place; I replaced it with the lookup in line at the site because a
   declined call was 30 instructions cheaper that way. Timed, the in-line form is the one that cost 5%, and the
   form the code has now is the stub again, for both kinds of site. Decided on instructions, twice, wrong, twice.
3. **The function guard, three times.** First the function's code and defaults in place of its version - which
   dropped what the version also stood for: a vectorcall an extension has replaced
   (`test_function_as_made`, caught in the next suite run, never committed). Then the version with the hook-free
   case in a cold block - which in a hook-free session is the path every spliced call takes. Then the form by the
   session.
4. **Counters "are available here"** - written into docs/80's memory note from `perf_event_paranoid` being 0,
   before opening one. The syscall is refused.
5. **Timings with something else running.** I rebuilt the runtime, ran `mypy` and a few tests while timing rows
   were being taken, more than once. Each table here says which rows had company; the conclusions rest on the
   pairs that did not.
6. **The clock, still.** Four times this block I planned around a timing run "nearly done" that had started two
   minutes before.
7. **The first table of section 10 put cold code down to the wrong instruction.** It had a row `(leave)` of 371
   lines on http_ping: a settled request executing 110 leave blocks. I wrote `x/hirleaves.py` to see which - and
   a settled call of http_ping leaves **never**. The backend keeps a block's comments at its label, the cold
   blocks (a close's slow way, a call's error arm) had none of their own, and each was read as part of whatever
   was written before it in the cold part of the function. Every block an instruction of the graph opens now
   starts with that instruction's heading (`Comment.heading`: the builder says it again, and so does an
   expansion), numbered, so the table is right to the block. It is still only right *to the block*: an
   instruction with no branch of its own - a local read, a copy - shares its block with what follows it and is
   counted there.
8. **An hour of timing two processes a variant, one after another, to learn that two are too few.** The close's
   layouts came out 6.96 / 6.92, 7.02 / 6.71 and 6.86 / 6.79 ms: one variant's own two processes 4.5% apart.
   `x/hirvary.py --jobs N --repeat K` is what I should have had at the start of the block (section 3).
9. **The close was laid out without reading the one piece of code that already had the answer.** docs/70 found
   that a branch's second target falls through, and `count_inline` - forty lines above the fast close in the same
   file - is laid out by it and says why. I rediscovered the fact from the backend's block walk, built a layout,
   timed it, committed it, and only then read `count_inline`, whose order is better (section 10's second step).
10. **"They pass alone, so it was the load."** Written into this document about three failures of the whole-tree
    run before I had looked. The second round failed the same three with the machine nearly idle. Two were my
    launcher (a background script has SIGINT ignored) and one was a real property of direct entries that a test
    had been measuring by accident (section 13). Forty minutes; it would have been ten if I had not had an
    explanation already.

## 9. A design, on paper: calls that pass `*args, **kwargs` on

*(Asked for as a proposal only; nothing of this is built.)*

**What it is for.** A sixth of sql_render's request (263,000 of 1,680,000 instructions, docs/80 section 5) is the
runtime binding arguments for one shape of function:

    def __call__(self, *args, **kwargs):                           # omcore/dispatch/methods.py
        if not args:
            raise TypeError(...)
        if (impl_att := dispatch(type_(args[0]))) is not None:
            return getattr_(self, impl_att)(*args, **kwargs)
        return base_func.__get__(self)(*args, **kwargs)

called as `renderer.render(node)`. Every such call makes a tuple for `args`, a dict for `kwargs` (empty, but made),
a frame for the wrapper, a frame for `dispatch` (a closure: a dict lookup), a bound method for `getattr_(self,
impl_att)`, and then `CALL_FUNCTION_EX` takes the tuple and the dict apart again to bind the same one argument to
the implementation's parameter. `functools.singledispatch`'s wrapper, decorators written with `functools.wraps`,
and `super().__init__(*args, **kwargs)` are the same shape; it is the commonest indirection in the libraries this
project is for.

**What the interpreter cannot do and a splice can.** When the *caller* is compiled and the wrapper is the site's
one known function, everything the wrapper allocates is knowable at the call: `args` is exactly the caller's
positional operands, `kwargs` is exactly empty (or the call's keywords). Spliced into the caller, with those two
kept as *descriptions* rather than objects:

| the wrapper's bytecode | with `args` = (v1, ..., vn) and `kwargs` = {} known | |
|---|---|---|
| `not args`, `len(args)` | a constant | folds the `raise` away |
| `args[0]`, `args[k]` for a constant `k` | the caller's value `v1`, `vk+1` | no tuple, no index |
| `type_(args[0])` | `TypeOf v1` - which a guard on `v1`'s class has usually made a constant | |
| `f(*args, **kwargs)` (`CALL_FUNCTION_EX`) | `f(v1, ..., vn)`: a `CALL` with positional operands | then a known call, a direct entry, or a further splice |
| `f(x, *args)` (`CALL_FUNCTION_EX` over a tuple built with `BUILD_TUPLE`/`LIST_EXTEND`/`LIST_TO_TUPLE`) | `f(x, v1, ..., vn)` | the same |
| anything else that touches `args` or `kwargs` | the tuple / the dict made there, once, and the description dropped | as an object from then on |

So the wrapper above becomes, in its caller: a guard that the receiver's class is the one seen; `dispatch(type(v1))`
- a call of a known closure, itself a candidate for the same splice (it is a dict lookup and two compares); a
guard on the attribute name it returned (or the general `getattr`); and a call of the implementation with one
positional argument. No tuple, no dict, no wrapper frame, no `CALL_FUNCTION_EX`.

**What it needs, in the order I would build it:**

1. *A spliced body may have `*args` and `**kwargs` parameters.* `_splice_function` binds parameters to the call's
   operands today and refuses any code whose arguments are not simply its first locals (docs/79 section 3). The
   binding grows two cases: the surplus positionals become a **virtual tuple**, the call's keywords (none, at a
   `CALL`) a **virtual dict** - values of the graph that stand for an object not yet made, as `Const` stands for
   one that exists. This is the escape analysis of docs/46 for two more types, and your answers there carry over
   (a tuple has no identity anyone may rely on before it escapes).
2. *The instructions that read a virtual tuple or dict without making it*: `TO_BOOL`/`UNARY_NOT`, `len`, a
   constant subscript, `CALL_FUNCTION_EX` whose `*` operand is it (and whose `**` operand is the virtual dict or
   absent), the `BUILD_TUPLE` + `LIST_EXTEND` + `LIST_TO_TUPLE` sequence the compiler emits for `f(x, *args)`.
   Each is a rule of the lifter like the ones for `isinstance` and `len` in bodies.
3. *Making it after all*: any other use - stored, returned, passed as an ordinary argument, iterated - emits
   `BuildTuple` / `BuildMap` at that point and replaces the description with the object. One rule, used by every
   instruction that has no rule of its own.
4. *The way out of the body* (docs/79's `CalleeFrame`): a frame state that mentions a virtual tuple makes it when
   the frame is made - the interpreter finishing the wrapper needs its `args` local to be a tuple. `CalleeFrame`
   already lists the body's locals as values; a virtual one is made on the way out and nowhere else.
5. *`CALL_FUNCTION_EX` as an instruction of the graph* where its operands are **not** virtual (the call inside
   the wrapper when the wrapper is *not* spliced, i.e. compiled on its own): today it is the baseline's generic
   instruction through `paal_call_function_ex` (20,462 instructions a request). With the tuple's length guarded
   it can lend the tuple's items as the window of an ordinary call. Smaller, and independent of 1-4.

**What it does not need:** a frame for the wrapper (your rule: no frame is made for a spliced body), a new kind of
call, or anything in the runtime.

**What it will not catch:** a wrapper that is not the site's one function (a megamorphic call of many wrappers);
`kwargs` that are really used (`kwargs.get(...)`, `**{**kwargs, 'x': 1}`) - made after all, correctly, at their
first such use; wrappers compiled on their own because their callers are not compiled.

**How I would judge it** (docs/80's rule): `x/hirbench.py real sql_render` on an idle machine, and
`x/hirfoot.py sql_render` for what a request executes from - the splice puts the wrapper's body at every call
site of it, and section 2 of this document is about what that costs.

**Size:** steps 1-4 are one block of work (the lifter's parameter binding, four rules, the way out, tests on every
way out as docs/79's bodies have). Step 5 is half a day on its own.

## 10. Where the lines are: `x/hirlines.py`, and the first thing it found

Section 2 says what a request pays for is the generated code it passes through. `x/hirlines.py PROGRAM` says which
instructions of hir's graph that code is. hir's lowering now writes each instruction of the graph into the asm as
a comment, as the built-in tier writes its bytecodes (`PAAL_DIAG=comments`; they change no code -
`paal/tests/test_comments.py --engine hir`); one request is single-stepped; and every machine instruction executed
is put down to the comment it stands under - instructions, bytes, 64-byte lines (a line shared between kinds
shared out by its bytes), places in the code.

One request of http_ping, as the code is at the end of the block (`./python x/hirlines.py http_ping 44`, at
5924346; 8,910 lines of generated code):

| instruction of the graph | executed | bytes | lines | of all | places | bytes a place |
|---|---|---|---|---|---|---|
| `Release` | 16,553 | 31,818 | 758 | 8.5% | 822 | 39 |
| `Generic LOAD_ATTR` | 20,562 | 35,763 | 674 | 7.6% | 76 | 471 |
| `LoadField` | 17,361 | 29,514 | 594 | 6.7% | 426 | 69 |
| `Generic CALL` | 9,049 | 20,796 | 476 | 5.4% | 35 | 594 |
| `CallKnown` | 8,803 | 27,887 | 442 | 5.0% | 178 | 157 |
| `GuardNoFrameObject` | 8,572 | 20,855 | 406 | 4.6% | 1,161 | 18 |
| `GuardType` | 10,889 | 22,462 | 399 | 4.5% | 764 | 29 |
| `Leaf` (an instruction by its helper) | 8,502 | 21,005 | 377 | 4.2% | 164 | 128 |
| `GuardGlobal` | 7,603 | 20,217 | 359 | 4.0% | 439 | 46 |
| `Return` | 5,826 | 8,154 | 300 | 3.4% | 273 | 30 |
| `Branch` | 5,342 | 12,072 | 292 | 3.3% | 433 | 28 |
| `Call` | 4,339 | 16,176 | 263 | 3.0% | 146 | 111 |
| `StoreField` | 5,228 | 15,566 | 257 | 2.9% | 182 | 86 |
| a function's entry | 9,897 | 16,714 | 255 | 2.9% | 214 | 78 |
| `CallC` | 4,406 | 13,605 | 235 | 2.6% | 91 | 150 |
| `CallBuiltin` | 3,354 | 11,712 | 234 | 2.6% | 68 | 172 |
| `CheckBreaker` | 3,439 | 9,297 | 170 | 1.9% | 483 | 19 |
| ... | | | | | | |
| every `Generic` (the embedded lowering) | 46,228 | 96,370 | 1,932 | 21.8% | 347 | 278 |
| every guard | 33,649 | 79,680 | 1,431 | 16.1% | 2,816 | 28 |
| every call | 20,902 | 69,380 | 1,174 | 13.2% | 483 | 144 |

and the same shares on all four, which I did not expect of four different programs:

| share of the lines of generated code a request passes through | http_ping | marshal | sql_render | json_stream |
|---|---|---|---|---|
| lines | 8,910 | 1,563 | 2,848 | 2,970 |
| every `Generic` | 21.8% | 15.7% | 21.3% | 20.4% |
| every guard | 16.1% | 16.9% | 14.7% | 14.6% |
| every call | 13.2% | 13.0% | 13.6% | 13.1% |
| `Release` | 8.5% | 8.4% | 6.7% | 8.9% |
| `LoadField` | 6.7% | 8.8% | 7.0% | 6.0% |

It is right to the block, not to the instruction (the backend keeps a block's comments at its label): an
instruction of the graph with no branch of its own - a local read, a copy - is counted with what follows it. And
the first version of it was wrong about cold code (section 8, item 7).

**Giving a reference up is the commonest single thing in the code a request passes through**, and before the
two changes below it was nearly twice as much: a request of http_ping executed from 9,681 lines of generated code
where it now executes from 8,910, and every line of the difference was a `Release` - 822 places in a request,
39 bytes executed at each now.

**A close, laid out - in two steps.** What a `Release` came to, for a reference that is this thread's and not
its last - nearly all of them - and what the first step made of it:

    movl 12(%r14), %esi          ; the local count          movl 12(%r14), %r8d
    movq (%r14), %r8             ; the owner                movq (%r14), %rax
    cmpq %r8, %rdx                                          cmpq %rax, %rdx
    jz .mine            ; TAKEN                             jnz .other          ; falls through
    ...                                                     movl %r8d, %r9d
  .mine:                                                    subl $2, %r9d
    movl %esi, %r9d                                         cmpl $-3, %r9d
    subl $2, %r9d                                           jae .other          ; falls through
    cmpl $-3, %r9d                                          subl $1, %r8d
    jb .fast            ; TAKEN, over 75 bytes              movl %r8d, 12(%r14)
    ...  immortal? mine and the last? another thread's:     jmp .after          ; over 23 bytes
    ...  save, call paal_close_shared_quiet, restore      .other:  immortal? -> .after
  .fast:                                                           mine, the last? -> the slow close (cold)
    subl $1, %esi                                                  another thread's -> the call (cold)
    movl %esi, 12(%r14)                                   .after:
    movl $0, %esi       ; "done" ...
  .join:
    cmpl $0, %esi       ; ... asked again
    jnz .slow

On the left, as it was: two taken branches round the arms for everything else, the one arm with a call in it -
another thread's object, which a program of one thread never has - in the middle of every site, and the answer
made into a 0 that the next instruction tests. 147 bytes a site, on two or three lines. On the right, the first
step (`paal/cpy/expand.py`, `_sr_close_fast_branch`): the two tests fall through to the decrement; no answer is made -
each arm goes where the branch on it would have sent it; the call is out of line. The same questions in the same
order. It rests on one fact about the backend - **a branch's second target is what is laid out next**, so the
rare arm is written first - which docs/70 had found and used for the in-line increment and decrement
(`count_inline`'s comment says it in so many words). The fast close was written four documents later, by me,
without it.

| one request (`x/hirvary.py --one P "cpy.expand:CLOSE_LAYOUT='...'" foot`, at d8dfa5e, which has the switch) | as it was | the call out of line | and the tests falling through | and everything but the decrement out of line |
|---|---|---|---|---|
| http_ping: lines of generated code | 9,681 | 9,387 | **9,247** (-4.5%) | 9,293 |
| http_ping: instructions of generated code | 215,557 | 214,169 | 211,273 | 209,173 |
| sql_render: lines of generated code | 3,072 | 2,975 | **2,956** (-3.8%) | 2,961 |
| sql_render: instructions of generated code | 266,415 | 265,007 | 261,225 | 259,285 |

(The last column sends immortal objects out of line too: fewer instructions, more lines - a `None` given up is
common enough that its arm is worth 23 bytes in line.)

**And the time**, six processes a variant, each kept to a last-level cache of its own, medians
(`./python x/hirvary.py http_ping,marshal,sql_render --jobs 6 --repeat 6 "was=cpy.expand:CLOSE_LAYOUT='joined-inline'"
"through=cpy.expand:CLOSE_LAYOUT='through'" "through-cold=cpy.expand:CLOSE_LAYOUT='through-cold'"`, at d8dfa5e;
six at a time run a little slower than one alone - compare along a row):

| ms a call: median of six (least - most) | as it was | the tests falling through | and everything else out of line |
|---|---|---|---|
| http_ping | 7.263 (7.151 - 7.432) | **7.037** (7.011 - 7.298), -3.1% | 7.016 (6.984 - 7.170), -3.4% |
| marshal | 3.401 (3.335 - 3.440) | **3.304** (3.258 - 3.436), -2.9% | 3.334 (3.322 - 3.361), -2.0% |
| sql_render | 4.171 (4.107 - 4.245) | 4.148 (4.124 - 4.202), -0.6% | 4.173 (4.071 - 4.252), none |

Three per cent of http_ping and marshal for moving 23 bytes and deleting three instructions at a kind of site.
The middle column is what the code was for an hour (c3eb745); then:

**A second step, the same afternoon: the order of the tests.** `count_inline` (docs/70) - the increment and
decrement in line - asks *immortal?* first, sends an immortal object on by one short branch, puts everything
else that is not the count's change out of line, and falls from the change into what follows. I had not looked
at it when I laid the close out; when I did, the close above was plainly the worse of the two: its decrement
still jumps over 23 bytes. In `count_inline`'s order it is one compare more and nothing to jump over:

    movl 12(%rdi), %esi          ; the local count
    cmpl $-1, %esi
    jz .after                    ; immortal: one short branch
    movq (%rdi), %r8             ; the owner
    cmpq %r8, %rdx
    jnz .shared                  ; another thread's: the call, cold
    cmpl $2, %esi
    jb .slow                     ; this thread's last reference: the slow close, cold
    subl $1, %esi
    movl %esi, 12(%rdi)
  .after:

| one request, generated code (`x/hirvary.py --one P "cpy.expand:CLOSE_TESTS='...'" foot`, at 97234ed, which has the switch) | the owner first, one range test | immortal first |
|---|---|---|
| http_ping: lines / instructions | 9,276 / 211,501 | **8,936** / 206,095 |
| marshal | 1,615 / 112,187 | **1,556** / 108,183 |
| sql_render | 2,953 / 261,216 | **2,851** / 256,220 |

| ms a call: median of six (least - most), `x/hirvary.py http_ping,marshal,sql_render --jobs 6 --repeat 6 "owner-first=cpy.expand:CLOSE_TESTS='owner-first'" "immortal-first=cpy.expand:CLOSE_TESTS='immortal-first'"` | the owner first | immortal first |
|---|---|---|
| http_ping | 7.171 (6.959 - 7.313) | **6.920** (6.879 - 7.108), -3.5% |
| marshal | 3.346 (3.281 - 3.392) | **3.307** (3.230 - 3.337), -1.1% |
| sql_render | 4.144 (4.072 - 4.226) | **4.090** (4.019 - 4.163), -1.3% |

Fewer lines *and* fewer instructions, and faster on all three. That is the close the code has (5924346). The two
steps together, by their medians: **http_ping 6.5% faster than this morning, marshal 4%, sql_render 2%** - from
one kind of site, with no question it asks changed.

**And section 2's two rates predicted it** - which is the first time they have been asked about something they
were not made from. Lines and instructions of generated code a request, before and after, at fifty cycles a line
and a third of a cycle an instruction, against the cycles of a request:

| | lines | instructions | predicted | measured |
|---|---|---|---|---|
| the first step: http_ping (920,000 cycles a request) | -434 | -4,284 | -2.5% | -3.1% |
| marshal (220,000) | -75 | -1,399 | -1.9% | -2.9% |
| sql_render (820,000) | -116 | -5,190 | -0.9% | -0.6% |
| the second step: http_ping | -340 | -5,406 | -2.0% | -3.5% |
| marshal | -59 | -4,004 | -1.9% | -1.1% |
| sql_render | -102 | -4,996 | -0.8% | -1.3% |

(The first step's marshal lines are `x/hirlines.py marshal`'s first line before and after, 1,686 and 1,611; the
rest are the tables above.) Six for six on the direction, within a point and a half on the size, with medians
that are themselves good to about one point. I would still not lean on fifty; but "count the lines" has now
called three experiments, in both directions, and "count the instructions" would have called the first step a
quarter of what it was.

**What else the table says** - the list for the next block, in lines:

1. **The embedded lowering is a fifth of the lines, at 150 to 280 bytes a place** - against 69 for a typed
   `LoadField` and 156 for a `CallKnown`. On http_ping: `LOAD_ATTR` at 76 places of 470 bytes each (what they
   are, by `x/hirweights.py http_ping`: mostly **properties** - the built-in tier's plan makes the getter's frame
   in line, at every such read - then attributes seen on several types); `CALL` at 35 places of 594 bytes;
   `CALL_KW` at two places of 1,417. A property read is a call of a known function with one argument: as a
   `CallKnown` it would be a third of the bytes, and with the getter's body spliced in - most are
   `return self._x` - a tenth. That is where I would start, and it is also the decoupling (section 11): every
   `Generic` typed is one instruction less lowered by the built-in tier.
2. **Guards are a sixth.** `GuardNoFrameObject` - has the Python that just ran taken this frame's object? - is
   asked after every call that can run Python: 1,161 places on http_ping, 18 bytes each, 4.6% of the lines (6% of
   sql_render's). `GuardGlobal` is 46 bytes at 439 places. `GuardType` is 29 bytes at 764. None of these is
   large; there are many, and several ask what the one before them asked.
3. **Calls are an eighth**, 143 bytes a place, before the two guards that follow each.
4. **`Release` is still a twelfth**, at about 40 bytes a place. What is left there is not layout. It is the
   reference that need not have been taken: a value loaded, looked at and given up again can be looked at
   without a count of its own. (Not one of the close's three tests. I asked whether "this thread's" implies
   "not immortal", which would let the first go: it does not - `_Py_RefcntAdd`, and a plain increment at
   `0xFFFFFFFE`, leave a count immortal with its owner still set.)
5. **`LoadField` is 6 to 9%**: 69 bytes a place, most of it the counted load's protocol against another thread
   writing the field meanwhile.
   And in every `Release` there are still nine bytes that are not its own: the frame's stack pointer, held back
   by `sink_frame_stores` since the call before, is stored on each quick arm of the close where they meet its
   slow one - because the slow arm leaves the field holding something else, and any call further on may be
   looked in on by another thread's collector. Two things tried at the end of the block, neither landed:
   *liveness* in that pass (a held-back store is made at a meet only if something can look at the field before
   it is stored again; `x/frame_store_liveness.patch`, its 33 tests pass) takes 60 lines of 8,952 off a request
   of http_ping and 17 of 2,848 off sql_render - right, too small to time, and in a pass both engines' frames
   depend on, so not without a full round of soaks it did not have time for; and what would catch the close -
   its slow arm ending with the frame as the quick arms owe it, so that the store stays held back through the
   meet - needs the lowering to know what is pending, which only the pass does today.
6. **No leaves.** `./python x/hirleaves.py <program>`: a settled call of the workload leaves for the interpreter
   0 times on all four programs. Whatever hir's code costs, it is not falling out of it.

## 11. The back-edge's check is hir's own; what hir still takes from the built-in tier

A loop's jump back does the eval breaker's work - signals, the collector, a request to stop - on its first trip and
every so many after, and it was the last instruction of the embedded lowering that ran Python on a path of its own
with this graph's locals pending. It is `ops.BackEdge` now, lowered beside `FOR_ITER` in `loops.py` (674898b): the
breaker compared with the word the code was entered at and a count of trips, in line - a word of the compile's own;
the runtime's check on a side path, pending locals written back before it; what it raises raised at the
`JUMP_BACKWARD`; and where it says the code is now watched, or the Python it ran took a frame object while locals
were pending, the frame handed to the interpreter as it stands. The built-in tier's, transcribed, as `FOR_ITER`
was. (One wrong result on the way, in the suite before the commit: an observed graph has to write its locals back
before the check, not only at it.)

With it the hooks through which the built-in tier's lowering called back into hir's - for a side path's flush,
the frame question, the label map - are gone: `_Host` is one method that answers "no".
`paal/hir/tests/test_loops.py` has the test that was missing: a signal arriving on the way round a loop whose
locals are machine numbers reads them, writes one through the frame, and the loop goes on with what was written.

`paal/hir/tests/test_independence.py` is at five names, in two places, and they are the two shortcuts hir was
built with:

- **the plans** (`codegen`, `SitePlans`, `PlansTaken`): the built-in tier's code generator is still run up to
  where its plans are made, for every function hir compiles;
- **the lowering of every instruction left as it is** (`_Lowering`, for `Generic`): section 10's table says how
  much of a request that is.

Neither went this block. The second is now a list one can read off `x/hirlines.py`; the first is a block of work
of its own.

## 12. What was not done, of the order we agreed

- **A class called with its `__init__` entered directly.** Looked at first (`x/callcost.py`'s `class_init`: 934
  instructions): the built-in tier's plan already splices the constructor where it can, and what is left is the
  allocation and the deallocation, not the frame. Nothing to enter directly that would be seen.
- **Defaults left out, as a direct call.** The entry would fill them (docs/80 section 5); with direct entries
  not a win and off, there was nothing to attach it to.
- **`SEND` / `await`.** A coroutine's resumes come from C (`_asyncio`'s task step), not from compiled code; the
  generator stub of docs/80 has no caller to stand behind there. docs/76's finding stands as it was.
- **The rest of the built-in tier out of hir**: `FOR_ITER` and the back-edge went (sections 4, 11); the plans
  and the generic instructions did not.
- **The eight hook-free failures**: five fixed by one bug (section 6); what is left is written up there. Hook-free
  hir is still some 6% slower than with the hook, and I do not know why.

What took their place was section 2 and what followed from it: once the time was in the lines, the remaining items
of a list drawn up from instruction counts were the wrong list.

## 13. What was run

From snapshots of the committed tree, as DEVELOPING.md has it. Two rounds: c3eb745 (the close laid out, its tests
in the first order), with everything below at once on the machine; then the last commit, which differs from it in
the order of a close's tests.

| on c3eb745 | |
|---|---|
| hir's tests with `--direct-entries` | 303 passed |
| hir's tests with `--hir-refs 8` | 302 passed; `test_stores.py::test_the_instruction_is_the_engines_own[clear]` failed (below) |
| the built-in tier's suite under hir (`paal/tests --engine hir`) | 424 passed, 237 skipped; again, alone: 426 passed, 235 skipped |
| ... with no hook (`--hookless`) | 403 passed, 258 skipped |
| the whole tree (`pytest paal`) | 3,521 passed, 4 failed - each passes alone (below) |
| full soak, hir | 110 modules, 0 differing (2 known), 13.4 min |
| full soak, hir with no hook | 110 modules, 0 differing (2 known), 12.1 min |
| arm64 Linux under emulation (`x/a64`): hir's loops, direct entries, calls, generators, resumed bodies, stores, identity | 105 passed, 1 skipped, 31 min |

| on 5924346 (the last commit to change code) | |
|---|---|
| the whole tree, alone | 3,522 passed, 3 failed (below) |
| hir's tests with `--direct-entries` | 301 passed; the two flaky store tests failed (below) |
| hir's tests with `--hir-refs 8` | 303 passed |
| the built-in tier's suite under hir | 424 passed, 237 skipped |
| ... with no hook | 403 passed, 258 skipped |
| full soak, hir | 110 modules, 0 differing (2 known), 12.4 min |
| full soak, the built-in tier | 110 modules, 0 differing (2 known), 12.9 min |
| quick soaks: hir with no hook; hir with direct entries | 24 modules, 0 differing (1 known), each |
| arm64 Linux under emulation: hir's loops, calls, resumed bodies, stores, identity | 71 passed, 2 failed (below) |
| `_rt`'s three files, `-U__linux__ -fsyntax-only -Wall -Wextra -Werror`, g++ and clang++ | clean |

**What failed, and what it was.**

- **The whole tree, twice, the same three tests** - which pass alone, so I first wrote them off as load. They
  were not load, and none was the code:
  - `test_branches.py::test_hot_loop_is_interruptible` and `test_loops.py::test_infinite_for_loop_is_interruptible`
    (the built-in tier's): each runs a subprocess that spins in compiled code until a SIGINT it sends itself. I
    had started both rounds from a script in the background; such a process has SIGINT ignored, its children
    inherit that, and Python then installs no handler for it. The loop was interruptible; nothing was
    interrupting it. The two scripts install the handler themselves now.
  - `test_direct_entries.py::test_recursion_through_direct_entries_ends_as_the_interpreters_does`: it reads the
    session's recursion limit, which `paal/pyqbe/tests/conftest.py` raises to 100,000 in a whole-tree run, and a
    recursion of 50,000 is then ended by the machine stack. **That one found something true**: since the entry
    became one shared function that *calls* the code (docs/80, section 1 here), a directly entered call is some
    230 bytes of machine stack - 30,000 levels fit in 8 MB and 40,000 do not, where hir without direct entries
    reaches 45,000 and the interpreter a million. Not a fault (compiled code has always recursed on the machine
    stack; CAVEATS.md, Depth, has the number now) but one more thing direct entries cost. The test pins its limit
    with `paal.testing.recursion_limit`, which was written for exactly this and which I had not used.
  - (and in the first round only, `test_exceptions.py::test_deopt_inside_a_handler_reraises_in_the_interpreter`:
    its compile was refused because another test of the same worker had left monitoring on. It has done that
    once before, in docs/80's runs.)

  With the three tests put right (0db2b11), the whole tree again, started in the background as before:
  **3,525 passed, none failed.**
- `test_stores.py::test_the_instruction_is_the_engines_own[clear]` and its neighbour
  `test_a_cache_cleared_whether_or_not_it_was_filled_makes_no_exception`: flaky under load all block, in most
  loaded runs, never alone. The test compiles a function as soon as it is hot; loaded, the compile sometimes
  reads the site before the first tier has a plan for its `DELETE_ATTR`, and the graph has the helper's form
  (`Leaf`) where the test wants the engine's own. The code is right either way, and I called it the test's
  problem all block; I am less sure now. It is section 14's last item in small: what a function is compiled
  *with* depends on when its compile ran, and hir's code does not record, so a function compiled before its
  first tier had seen a site keeps the slower form until a storm happens to take it back. Not fixed, and not
  only a test's problem.
- **A reference count that moved by five in ten calls, twice - and what it was.**
  `test_identity.py::test_a_jump_on_none_gives_up_what_it_tested_on_the_way_it_is_something`: `[not_none_or]` at
  09:52, on amd64, under load, before the close was touched; `[none_or]` in the second round's emulated arm64 run,
  after. The same figure both times - "reference counts over 10 calls, compiled: [5]; the interpreter: [0]" - and
  five is exactly where the test stops forgiving. It is the test that is *about* giving a reference up, and the
  close is what this block changed, so I did not want to leave it at a guess. In a scratch copy that logs every
  nonzero drift with the runtime's count of compiles before and after the measured calls: fourteen ordinary runs
  of the file, at up to 48 workers, **no drift at all**; six runs with the workers kept to one CPU, so that
  compiles land late (`taskset -c 3 ... -n 6`), two drifts, `[3]` and `[5]` - **each in a window in which exactly
  one compile landed**, none in any window without one. A compile that specializes on the argument keeps it,
  three or five times over, and takes it once; a path that leaks would take it at every call. The check now
  measures again, once, when a compile landed among the calls it measured, and says so if it still fails
  (`paal/hir/testing.py`; with no compile in between it fails as before). 303 passed with `--hir-refs 8` on it.
- Seen once this block, under load, not since: `test_late_retier.py::test_idle_waits_for_what_is_owed`.
- The count of skipped tests in the two suite rows moves by two or three between runs. I did not find which.

**Not run:** macOS.

## 14. For you

**Two things only you can run.**

1. The M4, with no `PAAL_DIAG` (section 7): `./python x/hirbench.py real --columns 'ceval,opto,hir,hir no hook'`,
   and what it prints after the table. If hir is slower than the interpreter there on a clean run, that is the
   next block's first task, before anything below. (**Rebuild `_rt` first** - `./python setup.py build_ext
   --inplace`: `rt.cc` changed in e9673a1, and a stale one fails in ways that look like something else. The
   tests there are worth a run too: this block's code has run on arm64 only under emulation, and
   `x/hirlines.py` and `x/hirvary.py --jobs` have run only on Linux and amd64 - `--repeat` alone works anywhere.)
2. Counters, on your Zen 2 if it has `perf`: `./python x/hirperf.py http_ping`. It prints cycles, instructions,
   branch misses, instruction-cache and instruction-TLB misses, data misses and front-end stalls per call for the
   interpreter, the built-in tier and hir. Section 2 rates a line at fifty cycles without being able to say
   *which* fifty; that table would. (Written here against a stand-in for `perf` - if it trips on the real one,
   the fix is in `measure()`.)

**One question.**

3. *Direct entries: keep the code?* They are off, tested on every run (`--direct-entries`, 303 tests, a quick
   soak), and at the end of this block about one per cent ahead where they were level at its start (section 1).
   The generator stub is part of them. I would keep them one more block and time them again after section 10's
   list has made call sites smaller: an entry that is a per cent ahead at 144 bytes a call may be more at 60.
   Against them: a second way into every function, and 230 bytes of machine stack a call (30,000 levels of
   recursion in 8 MB where hir without them reaches 45,000).

**What I would do next**, in this order, each judged by `x/hirvary.py --jobs 6 --repeat 6` and `x/hirlines.py`:

1. Property reads as hir's own instruction: a guard and a known call of the getter, then its body spliced
   (section 10, item 1). The largest single row that is not typed, and one generic bytecode fewer.
2. `Generic CALL` and `CALL_KW` by what they are (`x/hirweights.py`): 600 and 1,400 bytes a place.
3. The reference not taken: a value loaded, looked at and released without a count (the `Release` and
   `LoadField` rows together are a sixth of the lines) - and the nine bytes of stack pointer in every close
   (section 10, item 5; `x/frame_store_liveness.patch` is the half of it that is written).
4. The guards asked twice: `GuardNoFrameObject` after each of several calls in a row, a global's two words.
5. Then the plans (hir's own, the last three names of the built-in tier's) - and section 9's wrappers if you
   approve the design.
6. Why a process is not its twin. Two processes of one configuration end up to 4.5% apart, and the facts under
   the table at the top say what is different about them: one hir process left for the interpreter 553,000 times
   while it warmed up and made 792 compiles, the next 336,000 and 748. Which sites a storm gives up depends on
   what was compiled when, so the code a process settles with is not the same code twice - and a settled program
   4% slower than its twin is a finding about the storm policy, not noise to be averaged away. I averaged it
   away (six processes a side) because that was what the afternoon needed.
