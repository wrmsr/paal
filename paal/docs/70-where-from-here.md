# 70 - Where from here: what real code says, and five experiments

2026-11-15, a four-hour exploration asked for after docs/69: with rote in hand - an engine we could weave our own
profiling into - where does paal go, the goal being HotSpot's shape (warm-up accepted, several tiers, inlining the
main tool) on boring code like omcore's? Master gets this file and one change the exploration turned up that
could be finished and soaked - the call path, section 5. The experiments are on the branch `explore/after-rote`
(the last section says what is there and how to run it).

Every figure is against the PGO+LTO interpreter (docs/68), on this machine (Threadripper 3960X, Zen 2), and comes from
a script on that branch. Times are the best of 45 calls, settled; instruction counts are single-stepped
(paal.tools.footprint) and exact. The tables are of master as the block found it (1adaa4e), before the call-path
change.

## The short version

1. **On real code rote is slower than the interpreter, and the optimizing tier is ahead by less than it looks.**
   Over the four `bench real` workloads: rote 1.02-1.26x, the baseline tier 1.58-1.90x, the optimizing tier
   0.77-0.94x. The microbenchmarks (rote 0.91x there) do not predict this.
2. **It is not the instruction count.** Rote executes what the interpreter executes (0.95-1.03x) and takes up to a
   quarter longer; the optimizing tier executes 0.56x on the HTTP request and takes 0.85x. Both run fewer
   instructions per microsecond than the interpreter does. An HTTP request is 17,000 bytecode instructions, 7,400
   different ones, and we turn them into a megabyte of machine code run twice over: a simulation of this CPU's
   instruction caches and branch target buffer over the stepped traces put the loss there, and your counter runs
   (section 3, "Counted") confirm the place and the size: of the 383K cycles a request costs rote beyond the
   interpreter, 303K are cycles in which the front end delivered nothing, and the optimizing tier's 42% fewer
   instructions buy 11% fewer cycles because its front end starves more, not less. The model's own counts were all
   wrong, and with the trace decoded the counters name something more specific than size: **in code that runs
   twice a request, what costs is the taken branches** - a conditional the predictor has never seen is free if it
   falls through and a mispredict if it does not, and an indirect call is a mispredict. Our generated code takes
   the jump on its commonest paths and makes every helper call through a register.
3. **The eval-frame hook costs 15-17% on everything that is not compiled** - 460 instructions on every interpreted
   Python-to-Python call - which is the only reason a tier that compiles everything is needed at all. Both tiers we
   have for that job lose to the interpreter on real code.
4. **Experiment A - no hook.** A compiled function can be entered through its own vectorcall slot
   (`PyFunction_SetVectorcall`) and the hook left out: the interpreter then runs everything else at its full speed,
   every specialization intact. It works: same results, the optimizing tier's code as fast as under the hook (0.76 /
   0.89 / 0.93x against 0.78 / 0.90 / 0.96x). Under it rote is worse with every function it compiles.
5. **Experiment B - no baseline tier.** The interpreter's inline caches, read as rote reads them, are nearly the
   optimizing tier's whole profile: a 300-line adapter in place of the baseline's recorded feedback makes 95% of the
   same plans, each function compiles once, in about 0.15 s, and the program is never more than 1.10x the interpreter
   while it warms up. The HTTP server takes 266 compiles, 43 seconds of one thread; the built-in engine makes 609,
   on four threads for 50. Speed: 0.97 / 0.78 / 1.04 / 1.00x, against the built-in engine's 0.85 / 0.77 / 0.89 /
   0.94x.
6. **Experiment C - rote as a recording stage**, which is what you asked about. Thirty lines make rote's code
   record, as the baseline tier does, exactly where the caches are silent; the optimizing tier then compiles from
   both. It works end to end and is worth 0.03-0.06x on the HTTP server (0.91x), 0.04x on json_stream, nothing on
   the other two - and while a function is in it, it runs at rote's speed, 1.05-1.36x. Useful for the functions that
   need it; not a stage to send everything through.
7. **A profile woven into code every thread runs cannot be always on.** One shared counter per call makes a call 7x
   dearer at 8 threads and 15x at 32 (`python -m paal.rote.scaling`). Your "only some percent of the time" is not
   an optimization, it is a requirement.
8. **The call path is still the largest thing in our own code.** A Python frame entered from native code costs 1.5-2x
   what the interpreter's costs, on real code: rote gives back in calls everything unrolling gains it. Two reasons are
   one-line facts - 40% of the HTTP server's calls are of bound methods, which miss the fast path of docs/69, and 30%
   of its frames are entered by no CALL instruction at all (properties, `__init__`, `__call__`).

**What I would do**, in order (section 9): take the hook out; make the interpreter the first tier and feed the
optimizing tier from its caches, with rote's recording for the functions that need a second look; then put the
compiler work into frames (a callee's own entry, inlining that can stop half way) and into the size of what is
generated. Three of these need a decision from you first (section 10).

## 1. The scoreboard

`python paal/explore/real.py time WORKLOAD ENGINE out.json`, four compile workers, run until four two-second
windows compile nothing; two cells at a time on an otherwise idle machine:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| interpreter, per unit of work | 315.0 us | 79.7 us | 2086 us | 255.4 us |
| the hook installed, nothing compiled | 1.15x | 1.16x | 1.15x | 1.17x |
| baseline tier only | 1.75x | 1.90x | 1.84x | 1.58x |
| rote | 1.26x | 1.02x | 1.10x | 1.20x |
| optimizing tier | 0.85x | 0.77x | 0.89x | 0.94x |
| instructions: rote | 1.02x | 0.95x | 1.02x | 1.03x |
| instructions: optimizing tier | 0.56x | 0.72x | 0.81x | 0.84x |
| seconds to settle: rote | 28 | 13 | 18 | 13 |
| seconds to settle: optimizing tier | 50 | 14 | 37 | 31 |
| ... its compiles, for how many functions | 609 for 274 | 163 for 70 | 192 for 81 | 311 for 134 |
| ... seconds until a unit of work is under the interpreter's | 30 | 5 | 15 | 19 |

A timing here moves by 0.02x from one run to the next. The built-in engine's first two seconds run at 1.20-1.37x:
until a function's optimizing compile lands it runs under the hook or at the baseline tier's speed. Only marshal
has made up the work it lost by the time it settles.

(My first pass at this table ran twelve cells at once and had the HTTP server's optimizing tier still compiling
after fifteen minutes. That was the load, not the engine; I mention it because the same mistake - too many timing
processes at a time - cost me an hour elsewhere in this block.)

## 2. Where a request's instructions are

One HTTP request, by what the instructions are for (`python paal/explore/buckets.py http_ping`; the C functions
grouped by name):

| | interpreter | | rote | | optimizing tier | |
|---|---|---|---|---|---|---|
| the eval loop | 630K | 35% | - | | 6K | |
| generated code | - | | 342K | 19% | 259K | 26% |
| frames and calls | 242K | 13% | 478K | 26% | 208K | 21% |
| attribute lookup and store, dict lookups | 366K | 20% | 421K | 23% | 118K | 12% |
| `__tls_get_addr` (the thread state, looked up from C) | 113K | 6% | 117K | 6% | 56K | 6% |
| allocation, freeing, refcount merges | 210K | 12% | 210K | 11% | 162K | 16% |
| isinstance | 27K | 1% | 27K | 1% | 11K | 1% |
| everything else in C | 214K | 12% | 248K | 13% | 186K | 18% |
| total | 1,801K | | 1,843K | | 1,006K | |

Three things to read off it.

**The eval loop is a third of the interpreter's request.** Two thirds were never the interpreter's own: they are
the object model, in C. An engine that does what ceval does, instruction for instruction, has a third of the request
to work on, and the interpreter it competes with was compiled with a profile.

**Rote loses in calls what it gains by unrolling.** It replaces 630K instructions of eval loop with 342K of its own
and then spends 236K more than the interpreter on frames and calls: 248 more per Python frame entered (953 a
request). On sql_render frames and calls are 480K under the interpreter, 800K under rote and 686K - over a third of
everything it executes - under the optimizing tier, which inlines. Section 5 says which calls.

**What the optimizing tier wins, it wins in attribute lookup** (366K to 118K: its own caches for the forms the
interpreter does not specialize, docs/52) and in the eval loop. Frames it has barely moved.

## 3. Why time is not instructions

Instructions executed per microsecond, same runs:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| interpreter | 5,720 | 8,973 | 10,021 | 8,962 |
| rote | 4,640 | 8,421 | 9,276 | 7,679 |
| optimizing tier | 3,765 | 8,318 | 9,165 | 7,971 |

(The HTTP request makes a socket pair, writes, reads and closes it - kernel time no engine touches, and part of why
its row is low for all three; how much is not counted yet.) The engines
lose most where the code is widest: an HTTP request runs 17,066 bytecode instructions, and the three kinds of
request between them 7,447 different ones in 268 functions (`python paal/explore/distinct.py http_ping`) - each is
run two or three times a request.

`python paal/explore/sim.py` replays a stepped trace - every program counter of six requests, the second three
counted - through this CPU's front end as published: a 32 KB 8-way instruction cache, a 512 KB second-level cache
(given to code alone, which flatters everyone), 64- and 512-entry instruction TLBs, branch target buffers of 512
and 7,168 entries. Per request:

| http_ping | interpreter | rote |
|---|---|---|
| distinct 64-byte lines of code executed | 3,772 (236 KB) | 18,015 (1,126 KB) |
| first-level instruction cache misses | 31,929 | 65,843 |
| ... that the second-level cache also misses | 22 | 17,585 |
| taken branches whose site is in neither target buffer | 29 | 10,075 |
| instruction TLB misses that need a page walk | 1 | 745 |

On sql_render, whose code fits the second-level cache (387 KB under rote, 333 KB under the optimizing tier, 141 KB
interpreted), the same three engines have 32K, 65K and 53K first-level misses and 17K, 39K and 28K first-level
target-buffer misses a unit. The time rote loses on the HTTP request - what it takes beyond its
instruction count at the interpreter's rate - is 75 us, some 300,000 cycles: 17,585 trips to the third-level cache
and 10,075 redirected branches are that order of cost with nothing else added.

What this is and is not: it is a simulation with textbook sizes and no prefetcher, of the code side only. It says
the loss is the right size and in the right place; it does not prove it, and I could not move it with the one knob
there is (refcounts as calls instead of inline: 11% fewer lines, 1% more instructions, no difference in time I
could separate from noise). The M4, with six times the first-level instruction cache, is one test: if the model is
right, `bench real` there has the optimizing tier much nearer its instruction ratio. The other is to count.

### Counted

`python paal/explore/perfx.py http_ping` (on the branch) settles the workload under each engine in turn and runs
`perf stat` on itself, four events at a time. It cannot run in the container - the seccomp profile refuses
`perf_event_open` whatever `perf_event_paranoid` says - so these are your runs on the workstation, the same CPU,
2026-11-15. Per request, user and kernel together unless it says otherwise:

| http_ping | interpreter | rote | optimizing tier |
|---|---|---|---|
| time while counting | 300 us | 383 us | 266 us |
| cycles | 1,289K | 1,673K (1.30x) | 1,146K (0.89x) |
| instructions, user | 1,786K | 1,816K (1.02x) | 1,027K (0.58x) |
| instructions a cycle, user | 1.53 | 1.19 | 1.01 |
| instructions, kernel | 57K | 59K | 58K |
| cycles, kernel | 117K | 143K | 135K |
| **cycles the front end delivered nothing** | **407K (32%)** | **709K (42%)** | **543K (47%)** |
| lines of code filled from the second-level cache | 103K | 132K | 82K |
| lines of code filled from beyond it | 19K | 73K | 56K |
| redirects at decode (a branch no target buffer had) | 2.9K | 17.3K | 12.7K |
| mispredicted branches | 12.0K | 16.5K | 14.2K |
| ... indirect | 8.0K | 4.0K | 4.1K |
| ... returns | 1.7K | 2.1K | 2.0K |
| ... conditional (the rest) | 2.3K | 10.3K | 8.1K |
| uops that came from the op cache | 14% | 5% | 4% |
| page walks for code | 97 | 192 | 144 |
| first-level data cache misses | 36.6K | 39.4K | 24.8K |
| second-level data misses | 16.0K | 21.8K | 15.2K |

- **The stepper and the clock hold.** User instructions are 1.02x and 0.58x of the interpreter's; the stepper said
  1.02x and 0.56x.
- **It is the front end.** Rote's request takes 383K cycles more than the interpreter's, and 303K of them are
  cycles in which the front end had nothing to hand the rest of the core. The optimizing tier runs 759K fewer
  instructions and only 143K fewer cycles, because its starved cycles went *up* by 137K. With the interpreter's
  starved cycles it would be at 0.78x and not 0.89x; with the interpreter's per instruction, at 0.65x. The data
  side, the control, is flat.
- **The model had the place and the size right and every count wrong.** It said the interpreter's code fits the
  second-level cache (22 lines a request from beyond it) and rote's does not (17,585). Counted: 19K and 73K - the
  cache is shared with the request's data and with the kernel, and the core fetches down paths it then abandons.
  It said 29 and 10,075 branches in no target buffer; redirects at decode alone are 2.9K and 17.3K.
- **What I wrote here after the first run was wrong**, and is gone: that the model *over*stated instruction-cache
  misses, from perf's generic `L1-icache-load-misses` (15K a request under rote). On this CPU that event is a
  tenth of the lines actually filled (205K, counted on both sides of the second-level cache and agreeing to 1%), so
  it does not count misses as I took it to. I had not checked what it counts.
- **The kernel's share is 9-12% of the cycles**, for the same 57K instructions - which take 16-22% more cycles in
  a process full of our code. No engine touches it; it is what the first table of this section could not see.
- **Compiled code halves the indirect mispredicts and quadruples the conditional ones.** The interpreter's are its
  dispatch. Ours are the subject of the next part.
- The instruction TLB is not a cost (I gave the model a 512-entry second level; this CPU's has 1,024), and
  nothing here runs from the op cache to speak of, the interpreter included.

### Which branches

The counters say how many; the stepped trace says which. `python paal/explore/brkind.py` decodes every branch of
a trace (`brtrace.py`, which keeps the generated code's bytes) and asks, of each taken one, whether a target
buffer of this CPU's size would have had its site. Generated code alone, per request:

| | rote | optimizing tier |
|---|---|---|
| conditional branches run | 49,614 | 37,830 |
| ... taken | 13,414 | 9,967 |
| ... at a site taken *every* time it ran | 12,915 | 9,543 |
| ... taken, and the site in no target buffer | 5,930 | 4,499 |
| calls | 5,243 | 5,687 |
| ... through a register | all | all |
| ... the site in no target buffer | 2,418 | 2,670 |
| unconditional jumps | 4,815 | 3,200 |
| sites with a taken branch, the whole request | 14,854 | 13,326 |

(The interpreter's request has 4,321 such sites. The second-level target buffer holds 7,168.)

A branch site in code that runs twice a request is not in the predictor when it runs. What that costs depends on
the branch. A conditional one that is not taken costs nothing: with no entry it is predicted not taken. One that
is taken is a mispredict, found when it executes: sixteen cycles or so, and whatever the front end fetched in the
meantime. An indirect call has no target to predict: the same. A direct call or jump is corrected at decode, which
is cheap. So in such code **what a path costs is its taken branches, not its instructions** - and the model's
count of them matches the counters where they can be compared: conditional mispredicts 7.1K a request (rote) and
5.7K (optimizing tier) from sites with no entry, on top of the interpreter's own 1.6K of that kind, against 9.2K
and 7.2K counted; indirect ones 4.7K and 4.1K against 4.0K and 4.1K.

Two habits of our code generation are most of it, and neither is what the code computes:

1. **Every helper call is `movabs $address, %rax; call *%rax`.** An indirect call, at thousands of sites: some
   2,500 mispredicts a request under either engine. The same call made direct - to a stub shared by every site,
   which jumps through a table - is a decode redirect at worst, and the one indirect jump is always in the buffer.
2. **The common path is the taken one.** 96% of the taken conditionals in generated code are at sites that were
   taken every time: layout, not data. `python paal/explore/brwhat.py` disassembles what they jump over, and it
   is the reference counts. An incref of this thread's own mortal object - the commonest case there is - read:

        cmp  %rdx, %r13        ; this thread's?
        jne  A
        cmp  $-1, %ecx         ; immortal?
        jne  FAST              ; <- taken, every time
     A: cmp  $-1, %ecx
        je   DONE
        jmp  slow
     FAST: add $1, %ecx
        mov  %ecx, 12(%rax)
     DONE:

   An immortal object took two taken branches. pyqbe, like qbe, lays a `jnz`'s false target after it, and the
   expansion (`paal/cpy/expand.py`) had phrased each test as the common outcome.

### The first of them, tried

The reference counts, reordered (`count_inline` in `paal/cpy/expand.py`, on the branch `explore/fall-through`,
one commit on master): immortal? - done; another thread's? - the call, laid out cold; a close of the last
reference? - the call, cold; and the store falls through. The same three cases, the same code for each, another
order. A close pays one compare more than the fused range test of docs/69 did.

| http_ping, per request, generated code | rote | optimizing tier |
|---|---|---|
| conditional branches taken | 13,414 -> 10,967 | 9,967 -> 8,042 |
| ... the site in no target buffer | 5,930 -> 4,754 | 4,499 -> 3,610 |
| instructions, the whole request | 1,795K -> 1,794K | 993.5K -> 989.8K |

A fifth of the taken conditionals, a thousand modelled mispredicts a request: about 1% of its cycles, if the
sixteen is right. By the clock, one pair of runs a cell (master beside the change, at the same time): rote 4.2 /
4.5 / 1.4 / 3.0% faster on the four workloads; the optimizing tier 0.3 / 2.7% faster, 2.7% slower, 0.4% slower
- its run-to-run noise. Rote's is more than a thousand mispredicts account for and I would not quote it before
the counters have seen it. (My first reading of this, from one run, was "4-5% on both engines". Half of that was
the stale-landing bug of section 13 in the run I compared against, the rest that cell's own spread.) So: right
direction, small, cheap, and not on master - it changes how every reference count is laid out and deserves your
look and a counted run.

What is left on the same list, largest first, for the optimizing tier's HTTP request:

- **the calls through a register**: 5,400 a request, 2,600 of them at a site in no buffer. A direct call to a stub
  table at the head of each code arena (the stub: one indirect jump a helper, shared, always predicted). Needs
  relocation at attach; the largest single item.
- **the stack reference's tag test**: 1,900 taken a request - `test $1, ref; jne` over the whole close, taken
  when the reference is tagged. A site sees one kind: the first tier can note which (one bit), and the layout
  follow it; where the value is a known constant it is already folded.
- **the immortal test**: now one taken branch for an immortal object, some 600 a request. The same bit.
- **the two expansions that still use `owned_hot`** (a new reference with a result): some 900 a request.
- **unconditional jumps**: 3,200 a request, decode redirects - blocks pyqbe could have laid end to end.

And under all of it the volume itself: 56K lines of code a request fetched from beyond the second-level cache,
against the interpreter's 19K. Fewer bytes per bytecode is still the larger prize; the list above is what can be
had without it.

### What it changes

It reorders the work. Instructions saved are only worth their own time; code added costs every request, and a
taken branch added costs most. For flat code the measures of a tier are bytes of machine code run per bytecode
instruction - ours are at 126 (rote: 938 KB of generated code for those 7,447) and 106 (the optimizing tier:
786 KB) - and taken branches per bytecode instruction: 1.4 for rote's generated code on the HTTP request
(24,400 for 17,066 bytecodes), 1.1 for the optimizing tier's (19,400). Neither was a number we had.

## 4. The hook

What it costs code that is not compiled (`python paal/explore/hooktax.py`) is the second row of section 1: 15-17%.
Per call (`python paal/explore/trans.py`, the experiment's build; instructions for the call and its return, the
loop around it taken off):

| | `f1(i)` | `p.m(i)` | `p.prop` |
|---|---|---|---|
| interpreter to interpreter, no hook | 326 | 344 | 294 |
| interpreter to interpreter, under the hook | 784 | 845 | 925 |
| native to native (rote), under the hook | 332 | 343 | 834 |
| interpreter to native, under the hook | 683 | 744 | 831 |
| native to interpreter, under the hook | 666 | 677 | 927 |
| interpreter to native, no hook, by the entry of experiment A | 540 | 592 | 294 * |
| native to interpreter, no hook | 608 | 619 | 867 |
| native to native, no hook | 331 | 342 | 681 |

(* the interpreter's own LOAD_ATTR_PROPERTY pushes the getter's frame itself: the getter runs interpreted.)

With a hook installed the interpreter may not push a Python frame itself - CPython's rule, the `_CHECK_PEP_523`
guard of twelve specialized instructions - so every call of a Python function, from interpreted code, goes the long
way round: 460 instructions more, each. That tax is on the whole program from `install()` until each function is
compiled, and for good on whatever is not. It is why the built-in engine has a baseline tier, and why that tier
compiles everything it meets as soon as it can.

## 5. What the calls are

`python paal/explore/census.py` (sys.monitoring, under the interpreter), per unit of work:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| CALL instructions executed | 1,569 | 606 | 17,158 | 1,988 |
| ... of Python functions | 670 | 232 | 3,881 | 884 |
| ... of C functions and methods | 535 | 276 | 10,284 | 694 |
| ... of classes | 240 | 94 | 1,208 | 298 |
| Python frames entered | 953 | 343 | 6,060 | 1,303 |
| ... by no CALL instruction | 283 | 111 | 2,179 | 419 |
| generator and coroutine resumes | 8 | 0 | 4,854 | 53 |
| Python-call sites with one callee, by calls | 96.0% | 74.1% | 99.9% | 81.9% |
| ... with five or more | 0.0% | 25.9% | 0.0% | 16.6% |

- **A third of the frames are not calls.** On the HTTP request, 175 are property getters (and descriptors and
  callbacks out of C), 71 an `__init__` entered through its class's call, the rest `__contains__`, `__len__`,
  `__instancecheck__`, `__eq__`. Each goes through a C slot and back in through the hook; a property read is 833
  instructions under rote against the interpreter's 300 (docs/69). None of them is a site the direct call path of
  docs/69 covers.
- **Bound methods.** omcore's `check.not_none(x)` idiom - `check` an instance bound by an import - reads the method in
  the plain form, which makes a bound method, and calls that. Counting inside `paal_rt_call_py` in a settled rote run of
  the HTTP server: of 967 calls a request, 358 take the fast path, 271 are bound methods and fall to the general one, 15
  have defaults to fill, the rest are classes and other callables. On sql_render: 338, 360, 18. The two belong together:
  `not_none(self, v, msg=None)` is a bound method *and* a default. The fast path now takes both, as ceval does them
  (`_MAYBE_EXPAND_METHOD`, `initialize_locals`' defaults): rote's request is 43K instructions shorter on the HTTP
  server (2.3%), 12K on marshal (1.8%), 20K on sql_render (0.9%); the built-in engine's is within its run-to-run
  variation. This one is on master (b157fc3), with tests, after a full soak under each engine - of the branch's build of
  it and then of master's own (109 modules, 0 differing, four times). By the clock it is inside the 0.02x a timing moves
  by everywhere but marshal under rote (1.02x to 0.97x); on the glue suites rote is at 0.96x of the interpreter's
  instructions and the built-in engine at 0.65x (docs/69: 0.97x, 0.66x).
- **Polymorphism is not the obstacle to inlining.** Where a site has many callees it has very many (dispatch on a
  node's or a field's type: marshal, sql_render) - a table's job, not a guard's. Everything else is one callee.
- **What the present inliner says of the callees** (`why_not_inlinable`, by calls): spliceable as written 71% /
  83% / 37% / 42%. The rest, in order: generators (json_stream 23%), closures (sql_render 21%), `*args`/`**kwargs`
  (19%, 12%), keyword-only parameters (marshal 10%), and a first block that stores an attribute, tests `in`, or
  starts a loop.

## 6. What the interpreter already knows

Without a hook the interpreter specializes calls like everything else. Of the executions of instructions that have
specialized forms at all (37-46% of all bytecode executed), `python paal/explore/cacheprof.py`:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| specialized | 88.5% | 88.9% | 89.1% | 82.9% |
| CALL, CALL_KW | 100% | 100% | 100% | 100% |
| LOAD_GLOBAL | 100% | 100% | 100% | 100% |
| LOAD_ATTR | 80.2% | 83.1% | 82.8% | 66.3% |
| STORE_ATTR | 67.4% | - | - | 80.0% |
| TO_BOOL | 90.2% | 81.4% | 95.4% | 60.5% |

Each specialized site holds, in its cache, what the baseline tier's feedback records: the version of the type an
attribute was read from, the version of the function a call went to. That is a type profile and a call-target
profile, kept up to date at no cost to us, for every function in the program whether we have ever looked at it or
not.

Two things it is not. It is not complete: the unspecialized fifth of attribute reads on the HTTP request is led by
the same `check.not_none` reads, and those are the reads the optimizing tier's own planners exist for. And in the
free-threaded build it is versions, not objects: CPython keeps a table from a type's version to the type, and from
a function's version to the function, only with the GIL (`_PyType_LookupByVersion` returns NULL;
`_PyFunction_SetVersion` skips its cache). Something of ours has to map them back.

## 7. The experiments

### A. A function entered through its own vectorcall slot

`PyFunction_SetVectorcall` gives a function a C entry of ours. A function with one has no version, so the
interpreter never specializes a call of it into a form that pushes its frame inline, and its unspecialized CALL
checks for exactly this and goes through `PyObject_Vectorcall` (bytecodes.c, `_DO_CALL`). Every other function is
left to the interpreter as CPython ships it. `paal_function_vectorcall` on the branch is that entry: the exact-
arguments case as `paal_rt_call_py` has it, any other shape through CPython's own binding
(`_PyEvalFramePushAndInit`), a function that is not ready through the default.

`python paal/explore/nohook.py WORKLOAD all|top [K] [rote|builtin]` settles a workload under the hook as now, gives
every compiled function the entry, takes the hook out and times it again; with `top K` only the K functions that
executed the most generated instructions keep their code.

| no hook: rote, the K hottest compiled | http_ping | marshal | sql_render |
|---|---|---|---|
| 0 | 1.01x | 1.02x | 1.00x |
| 10 | 1.09x | 1.03x | 1.15x |
| 20 | 1.09x | 1.04x | 1.19x |
| 40 | 1.14x | 1.03x | 1.20x |
| 80 | 1.20x | 1.01x | 1.23x |
| all | 1.28x | 1.02x | 1.14x |
| under the hook, all | 1.27x | 1.01x | 1.19x |

| no hook: optimizing tier, the K hottest | marshal | json_stream | sql_render |
|---|---|---|---|
| 0 | 0.98x | 1.00x | 1.01x |
| 10 | 0.87x | 0.90x | 1.02x |
| 20 | 0.85x | 0.89x | - |
| 40 | 0.89x | 0.89x | 1.01x |
| 80 | 0.80x | 0.89x | 0.99x |
| all | 0.76x | 0.89x | 0.93x |
| under the hook, all | 0.78x | 0.90x | 0.96x |

(The last two rows of each table are from the final build, each run alone on a quiet machine. The K rows were run
four processes at a time and, in the second table, before the entry bound keywords and defaults itself - they are
the shape, to two figures.)

- Row 0 is the point of the exercise: with nothing compiled the program is the interpreter, to within the noise.
- For rote there is no K that helps. With the hook gone and nothing forcing its hand, the best rote configuration
  on real code is not to use it.
- For the optimizing tier the hook was not carrying anything: all of its code, entered this way, is as fast or a
  little faster on all three. json_stream gets all of its gain from ten functions - its generators run in the
  interpreter either way, see below.

**Which functions are hot, without a hook to count them.** `python paal/explore/hotcount.py WORKLOAD`: a
`sys.monitoring` PY_START callback counts a code object's entries and returns `DISABLE` at the twentieth, which
takes the instrumentation off that function for good. The first call of the workload runs at 1.24-1.59x (22 to 174
callbacks a unit); sixty calls later there are none; settled, with the event still switched on for any code not yet
seen, the three workloads run at 1.00x of the interpreter. It names 271, 131 and 68 functions hot; the hook's
counter, 273, 133 and 70. That is a Python callback; the count is deterministic, as `threshold=` is now. (The
runtime treats any monitoring as a reason to run a frame interpreted, docs/41: it would have to not count its own
tool.)

What this costs, and where it does not reach:

- **Crossing costs.** Interpreter to native is 214 instructions more than interpreter to interpreter, native to
  interpreter 282 more (section 4's table). A function compiled alone in the middle of interpreted code pays both
  on every call. That is the price of row 10 on sql_render, and it argues for promoting call trees, not functions.
- **Generators and coroutines cannot be entered this way.** A generator is resumed by `gen_send_ex` calling
  `_PyEval_EvalFrame`, which is the hook or nothing. Without the hook their bodies run in the interpreter - which
  today loses nothing: on gen_pipeline and await_chain both engines are behind the interpreter, 1.04-1.23x - unless
  a native caller drives the frame itself, which a FOR_ITER or SEND form in generated code could. For a server
  written as coroutines that is most of the program, and the open question of this route.
- **`PyFunction_SetVectorcall` stops the world** in the free-threaded build (funcobject.c), once per function given
  an entry. docs/63's rule says no. The two fields it sets can be stored without it - a thread that already passed
  its version check runs that one call the old way, which is the same function - but that is ours to argue, not
  CPython's API.
- **It is per function object, not per code object.** Functions made after their code was compiled (closures) need
  the entry as they are made: a function watcher (`PyFunction_AddWatcher`) sees each creation.
- **A few interpreter forms bypass it**: LOAD_ATTR_PROPERTY and CALL_ALLOC_AND_ENTER_INIT push the getter's or
  `__init__`'s frame without consulting its vectorcall. Called from interpreted code those bodies run interpreted.
  Correct, and not native.

### B. The optimizing tier compiled from the interpreter's caches

`paal/explore/cachefed.py` on the branch. `CacheFeedback` has `FeedbackBuffer.readout()`'s shape - the one thing
the optimizing code generator asks of its feedback - and fills it from a code object's bytecode as it stands: the
specialized opcode gives the operand types of a BINARY_OP, COMPARE_OP, TO_BOOL, CONTAINS_OP or STORE_SUBSCR; a
LOAD_ATTR's or STORE_ATTR's cache gives the receiver's type by version; a CALL's gives the callee by version, a
class, or which builtin. A site still on its head opcode with its counter untouched was never run. Nothing else in
the tier is changed; `compile_function` runs `OptoCompiler` on it, attaches the code and sets the entry of A.

The plans the two routes make, marshal, 65 functions (`python paal/explore/plans.py marshal cache|baseline`):

| | from the baseline's feedback | from the caches |
|---|---|---|
| attribute caches | 84 | 80 |
| method caches | 53 | 50 |
| known calls | 37 | 36 |
| spliced bodies | 11 | 17 |
| ... specialized from the callee's own profile | 9 | 15 |
| specialized arithmetic and compares | 28 | 26 |
| builtin calls, C calls | 18, 12 | 17, 10 |
| properties | 4 | 5 |
| compiles it took | 65, then 23 re-tiers and 8 storm recompiles | 65 |

`python paal/explore/cf.py WORKLOAD 300`: no hook from the start and no baseline tier; every function that ran
(the script takes the K that executed the most bytecode; 300 is all of them) compiled one after another on the main
thread; then what the runtime's storm recompile does, by hand (`cachefed.withdraw_stormed`: a plan that deopts
sixteen times in forty calls is withdrawn and the function compiled again - four functions on marshal, and worth
0.06x there). Each run alone on a quiet machine:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| cache-fed | 0.97x | 0.78x | 1.04x | 1.00x |
| functions compiled; seconds, one thread; storm recompiles | 266; 43; 8 | 67; 12; 4 | 70; 10; 1 | 122; 13; 7 |
| instructions, of the interpreter's | 0.69x | 0.80x | - | 0.89x |
| the built-in engine, settled, under the hook | 0.85x | 0.77x | 0.89x | 0.94x |
| ... its instructions | 0.56x | 0.72x | 0.81x | 0.84x |

All four give the interpreter's results; no compile failed. With fewer functions compiled it sits between 1.00x
and these (marshal has all it gets from its ten hottest), never above 1.10x at any stage I measured. So the
information is there and the route is short: the HTTP server takes 266 compiles, one for each function, 43 seconds
of one thread - where the built-in engine makes 609 on four threads in 50, and runs at 1.2x and more until they
land. The speed is level on marshal and 0.06-0.15x behind on the others.

Where the rest is (`python paal/explore/ladderstep.py WORKLOAD out.json 3 --no-stage`, then the buckets of
section 2; instructions per unit of work, cache-fed less built-in):

| | http_ping | marshal | sql_render |
|---|---|---|---|
| in all | +231K | +62K | +119K |
| frames and calls | +102K | +10K | +10K |
| attribute lookup and store, dict lookups | +66K | +20K | +63K |
| the eval loop (bodies not entered natively) | +11K | +10K | +37K |
| generated code | -3K | -2K | -22K |
| the rest | +55K | +23K | +33K |

- **The generated code is as good**: it executes slightly fewer instructions than the built-in engine's.
- **Sites the interpreter did not specialize.** The baseline tier records a receiver type at every attribute site;
  the caches have one only where the interpreter could use it, and none at all for the `self` of a `super()`
  call. `cachefed.INFER` fills some in without running anything - a receiver that is a module global has that
  global's type; a local has the one type it shows at the sites the interpreter did specialize - worth 0.03x on
  marshal. Experiment C is the other way to get them.
- **Versions to objects.** The experiment finds the type or function behind a version by walking the heap
  (`gc.get_objects`), which nothing of ours may do (docs/63). It stands in for a table running code would fill.
- **Driver artifacts**, in the figures above and not the design's: my hotness pass leaves monitoring data on every
  code object, which sends each call's "is this code monitored" test the long way (6K instructions a unit on
  marshal); a handful of functions the heap walk found no function object for stay interpreted.

Two things this ran into that anything built on it has to respect:

- **An entry erases what the interpreter knows about who is called.** A function with a vectorcall of its own has
  no version, so a CALL of it can no longer be specialized, and the cache at every site that calls it stops naming
  it. The caches have to be read before the callees get entries (`cachefed.snapshot`), and after that the
  interpreter is no longer a source of call targets for promoted functions: a recompile needs what was read, or
  our own recording.
- **A wrong plan needs withdrawing.** Feedback is a guess from one context applied in another; the built-in runtime
  has the machinery for the misses (docs/53, 62) and this needs the same.

### C. Rote as the recording stage

The piece your question was about. `paal.rote.compiler.RECORD` (on the branch) gives a rote compile the baseline
tier's feedback buffer. Rote lowers an instruction through the baseline's own lowering wherever the interpreter's
specialized form was not compiled in or did not apply, and for every call of a Python function - and that lowering
records, as it does in the baseline tier's code. So rote's code records exactly where the caches are silent, with
its fast paths untouched, and the types it records are noted with the runtime as objects (docs/63): no version
table for them. It took thirty lines. `cachefed.MergedFeedback` is the caches where the interpreter specialized
and the recording where it ran an instruction unspecialized.

`python paal/explore/ladder.py WORKLOAD 300 30`: no hook; every function compiled by rote with recording and
entered by vectorcall; thirty calls of the workload; then every function compiled by the optimizing tier from
caches and recording, storm recompiles as in B. Each run alone:

| | http_ping | marshal | json_stream | sql_render |
|---|---|---|---|---|
| while recording (rote's code, with the recording) | 1.36x | 1.11x | 1.05x | 1.21x |
| sites that recorded something, of those instrumented | 751 of 4,320 | 113 of 880 | 117 of 1,062 | 197 of 964 |
| then optimized | 0.91x | 0.80x | 1.00x | 0.99x |
| B, no recording stage | 0.97x | 0.78x | 1.04x | 1.00x |
| seconds, one thread: rote stage, optimizing stage | 73, 48 | 17, 12 | 20, 12 | 19, 15 |

It runs end to end and gives the interpreter's results. The recording is worth 0.06x on the HTTP server and 0.04x
on json_stream, nothing on the other two; B's figure for the HTTP server was 0.94x in another run, so call the
first 0.03-0.06x. Using a callee's recording for its spliced body as well, or the recording wherever the caches
have no answer, changed nothing I could measure (`--merge-callees`, `--merge-all`: 0.91 and 0.94x on the HTTP
server, within 0.03x on the rest).

What I take from it:

- **The recording stage is cheap to have and modest in effect.** Most of what the optimizing tier wants is in the
  caches already; a tenth to a fifth of the sites record anything, and the plans barely change (on marshal the
  recording answers 47 operands of some 900 sites). What it adds is not all good, either: a callee only the
  recording named, `check.isinstance` on marshal, was spliced and deopted on every call until the storm recompile
  withdrew it.
- **Its cost is real while it lasts**: 1.05-1.36x for as long as a function sits in it - rote's own cost on real
  code (section 1) - plus the compile, which is longer than the optimizing compile that follows. As a stage every
  hot function passes through on its way up, that is a worse warm-up than B's, for a few points at the end. As a
  stage for the functions whose first optimizing compile left attribute sites generic or calls unknown, it is
  affordable.
- **What it is needed for regardless** is the two things the caches cannot give: objects for versions without a
  heap walk, and call targets once callees have entries (B's first constraint).

A warning for whoever runs these scripts: rote's code asks the session's compile thread for a recompile when the
bytecode has moved on, and in a session installed as the built-in engine that thread compiles the function its own
way, from the recording, over the top of what the script attached. The scripts stop the compile threads. Before
they did, the ladder measured 0.93-0.99x on marshal and I took it for a property of the stage.

### D. What a shared counter costs

`python -m paal.rote.scaling 1 8 16 32` (docs/66's tool; one small function called from N threads; the third
column arms the runtime's recompile counter, which is one store per call to memory all the threads share). Run
while other measurements were going, so the absolute figures are soft; the ratio is not:

| threads | interpreter | rote | rote, one shared store per call |
|---|---|---|---|
| 1 | 49.8 ns | 57.6 ns | 70.0 ns |
| 8 | 50.6 | 59.3 | 441.3 |
| 16 | 67.1 | 61.6 | 887.6 |
| 32 | 107.4 | 96.5 | 1,484.1 |

The baseline tier's feedback is a store per instrumented site into a buffer every thread shares - it writes only
on a change of state, which is the same thing done carefully. Anything woven in to count (branches taken, block
entries, calls) cannot be done carefully. It has to be per thread, or brief.

### E. Smaller code, the one knob there is

Rote with refcounts as calls (`legalize(inline_refcounts=False)`): 14,656 lines of generated code touched on the
HTTP request become 13,040, instructions 1.2% more. Time: no difference I can vouch for; the run shared the machine.
Not enough of a change to test section 3 with. The test needs a tier built to be small.

## 8. What I make of rote

As the tier that compiles everything, the data is against it: on real code it executes the interpreter's
instruction count from five times the code, and with the hook gone there is nothing left for it to save. I do not
see a cheap fix. Its per-site code is already what ceval's is; what would make it small - every form a call to
one shared copy, as V8's Sparkplug does - is a different engine, and its ceiling is still the third of the request
that is eval loop.

What it built is worth more than what it runs. Three pieces carry straight over:

- **Reading the interpreter** (`rote.dsl`, `rote.snapshot`): families, forms, cache layouts, every thread's copy
  of the bytecode. Experiment B is that, pointed at the optimizing tier.
- **63 specialized forms as emitters**, each pinned to CPython's definition. Where the optimizing tier has no plan
  of its own for a site, it lowers the instruction generically, by a helper call; the interpreter's own form is
  better than that and is already written.
- **A place to weave a profile.** Its code is the frame's state at every instruction, so entering and leaving it
  is free of bookkeeping, and it already separates the paths the interpreter knows from the ones it does not.
  Experiment C is that, and it cost thirty lines.

## 9. Where I would go

The ladder, as I would now draw it:

    interpreter, unhooked        everything; its inline caches are the standing profile
         |   a function is hot (counted for its first N entries: experiment A)
    optimizing tier              compiled from a snapshot of the caches, entered by vectorcall;
         |                       a deopt goes to the interpreter, as now
         |   its code still has generic attribute sites or unknown calls that run often, or its plans keep
         |   being withdrawn
    rote + recording             that function, for some hundreds of calls
         |
    optimizing tier, again       from caches and recording

This is HotSpot's shape with the stages in a different order, because our interpreter already profiles: the
recording stage is not on the way up, it is where a function goes when its first optimized code shows the profile
was not enough. That keeps the common path at experiment B's warm-up and spends rote's 1.05-1.36x only where
experiment C says there is something to gain. It is also short-lived by design, which answers experiment D: its
shared stores stop when the function leaves it. Re-profiling a function whose deopts say its profile has aged is
the same move.

The work, in the order I would take it:

1. **The entry, properly** (A): stores without the stop-the-world, a function watcher for functions made later,
   the hook kept as a switch until the generator question is answered. On its own this makes `install()` free:
   the program is never slower than the interpreter for having paal in it.
2. **Cache-fed compiles in the runtime** (B): the adapter as the optimizing tier's feedback source, the compile
   thread and storm handling it has now, and a version table filled by running code. Hotness without the hook is
   new - `sys.monitoring`'s PY_START with each location disabled after N, or a sampler on the eval breaker; the
   first is deterministic, which the tests want. This retires the baseline tier from the warm-up path. I would
   keep its code until the next step is in.
3. **Rote's recording as the second look** (C): for a function whose optimized code is short of types or
   targets, and as the one source of call targets once callees have entries.
4. **Frames.** The largest item in our own instructions on every workload (section 2), and the one inlining exists
   to remove:
   - *the frames that are not calls* - property getters, `__init__` through a class call, `__call__`: a third of
     all frames, none on a fast path today;
   - *bound methods and defaults on the direct call path* - 40% of the HTTP server's calls; done (section 5);
   - *a callee's own entry*: generated code that builds its frame knowing its size, its locals and its code,
     called directly by a caller that has guarded the callee. `paal_rt_call_py` runs 216 instructions for a call
     and its return, much of it finding out what a compiled pair already knows; I size a frame built by its
     callee at 80-100, and have not built it;
   - *inlining that can stop half way.* Today a spliced body must be pure up to anything that can fail, because
     its only exit is to run the whole call again in the interpreter - which is what refuses bodies that store,
     loop, or call something not itself spliced. The alternative: at the failing instruction build the callee's
     frame as it would be there, let the interpreter finish that frame, and continue natively after the call.
     Nothing is run twice, so purity stops mattering. This is the one piece of new compiler machinery I would
     put ahead of any other; it is what lets "inline it" be the answer to most of section 5's list.
5. **The front end** - section 3 held up under `perf`, and this moves up: it is where the optimizing tier's
   saved instructions go. First the taken branches, which are cheap to remove (the list at the end of section 3:
   direct calls through a stub table, the common path falling through, a tag bit from the first tier); then size
   proper - compile call trees not functions, cold arms as exits not code. Count taken branches and bytes per
   bytecode instruction as we now count instructions; `brkind.py` does the first from a stepped trace, with no
   counters needed.

What I would not do: tune rote further as a tier; add inline caches to the baseline tier (docs/62's shelved
item - B makes the baseline tier unnecessary instead); chase the eval-loop third when frames and attribute lookup
are larger and ours.

## 10. Decisions that are yours

1. **The hook.** Going without it means generator and coroutine bodies run in the interpreter until native callers
   drive them. For sync code that costs nothing measurable today. For an asyncio server it is most of the program.
   Is the first target sync, or do I need the generator answer before this route is worth taking?
2. **One stop-the-world per function given an entry**, by CPython's API, or our own stores of two fields without
   it?
3. **The baseline tier.** Retire it from the warm-up path once cache-fed compiles match it, keeping it only as a
   test oracle?
4. **`perf stat`** on the workstation - done, thank you: section 3. Still open: `bench real` on the M4 (six times
   the first-level instruction cache, a larger target buffer: the optimizing tier should be nearer its
   instruction ratio there), and one more `perfx.py http_ping` on `explore/fall-through`, which would say what
   the reordered reference counts are worth - the clock here cannot. The script is on `explore/after-rote`
   only; it imports nothing but `paal` and takes that from the directory it is run in, so one copy outside the
   tree measures whatever is checked out (master is the before: the two differ in `paal/cpy/expand.py` alone
   where code is concerned, and nothing needs rebuilding between them):

       git show explore/after-rote:paal/explore/perfx.py > /tmp/perfx.py
       git checkout master && python /tmp/perfx.py http_ping
       git checkout explore/fall-through && python /tmp/perfx.py http_ping

   For the M4, which has no `perf`: `score.py`, on the same branch and run the same way against master - the
   four workloads under each engine, timed, and on macOS the process's instructions and cycles a unit of work
   (`proc_pid_rusage`; that read is written from the header and not yet run on macOS - it checks what it gets
   against the clock and leaves the rows out if they are not a core's numbers):

       git show explore/after-rote:paal/explore/score.py > /tmp/score.py      # where the branch is; copy it over
       python /tmp/score.py                                                   # on the M4, in master, built

## 11. What is on the branch

`explore/after-rote`, off master at 1adaa4e. Experiment code, not for merging as it is:

- `paal/_rt/rt.cc`: `paal_function_vectorcall` and `_rt.set_function_entry(func, on)`; `_rt.unhook()` (the hook
  out, the session left); `_rt.peek_version(obj)`. Counters behind `PAAL_EXPLORE_COUNTERS` for the two call-path
  censuses.
- `paal/explore/cachefed.py`: `CacheFeedback`, `MergedFeedback`, `Tables` (the heap walk, marked as such),
  `snapshot`, `compile_function`, `withdraw_stormed`.
- `paal/rote/compiler.py`: `RECORD` (experiment C: a rote compile carries the baseline's feedback buffer),
  `INLINE_REFCOUNTS` (experiment E).
- `paal_rt_call_py`: a bound method expanded and trailing defaults filled on the fast path (section 5) - the
  branch is where it was soaked; master has it too.
- `paal/explore/*.py`, the measurements, each a script run from the repository root; `paal/explore/README.md` has
  the command for every table above - `perfx.py` (the counters), `brtrace.py` / `brkind.py` / `brwhat.py` /
  `brshow.py` (a trace's branches: by kind, what the always-taken ones jump over, one site's listing) and
  `stormcheck.py` (section 13) among them.

And a second branch, `explore/fall-through`: one commit on master, the reordered reference counts of section 3.

Validated as far as this: the four workloads give the interpreter's results in every configuration above; the
branch passes master's test suite (`pytest paal`: 3114 passed, 10 xfailed; `pytest paal/tests paal/rote --engine
rote`: 407 passed) and the full soak under each engine (109 modules, 0 differing) - which exercise the call-path
change and nothing else of the branch: the entry, the adapter and the recording run only when an experiment's
script asks for them. amd64 only: the C compiles for the other platforms (`-U__linux__`, both compilers) and has
not been run there.

## 12. A sketch: the spliced body that can stop half way

Section 9's item 4 puts this ahead of everything else in the compiler, so here is what it would be made of. I
have read the code for it and built none of it.

What is there (docs/29, `lowering._InlineCtx`, `_emit_inline_deopt`): a spliced body runs on a *scratch frame* - a
stack-allocated area laid out as a frame's `localsplus` is, the callee's locals and then its operand stack, with
the arguments in the first locals as borrows of the caller's call window, which stays whole on the caller's
visible stack. When anything in the body cannot go on - a guard, an error - the deopt releases the scratch and
hands the *caller's* frame to the interpreter at the CALL, which runs the call again from the top. Hence the rule
that a body be pure up to anything that can fail, and hence every refusal of the form "its first block has
STORE_ATTR".

What it would be instead, at the failing instruction (its bytecode offset in the callee is known where the deopt
is emitted, and the materialize discipline already keeps every scratch slot below the fault valid):

1. push a real frame for the callee (`paal_frame_push`: the function is the one the splice's guard checked);
2. move the scratch into it - locals and operand stack, the slots as they are, the borrowed arguments given
   references of their own - and point its `instr_ptr` at the failing instruction;
3. leave the caller's frame as a native caller's is during a call - stack pointer below the window, `instr_ptr`
   at the CALL;
4. let the interpreter finish the callee's frame (`paal_rt_resume_in_interpreter` does this for a function's own
   frame today: thread-local bytecode, recursion counts, the frame chain);
5. close the caller's window as a completed call would, and go on natively where the body's returns already
   meet - with the result, or to the CALL's error path.

Nothing is run twice. A nested body materializes its enclosing bodies' frames too and the interpreter finishes
them innermost first; the native code resumes only in the real caller. One runtime helper, and
`_emit_inline_deopt` calling it in place of the release-and-return.

What it lifts, on the HTTP server as the optimizing tier leaves it today (`python -m paal.tools.bench_real calls
http_ping`: native entries by callee, and the inliner's reason where it has one). Of the interpreter's 953 frames
a request, 548 are still entered:

| why the callee is still entered | a request | |
|---|---|---|
| its body could be spliced: the site decided not to | 262 | 48% |
| purity: its first block has an instruction a body may not (a store or delete of an attribute, `in`, the start of an iteration, a list, tuple or dict built, a keyword call, an unpack, a format); a loop, or no return, on its hot path | 182 | 33% |
| keyword-only parameters | 49 | 9% |
| a closure | 30 | 5% |
| a generator | 18 | 3% |
| `*args` or `**kwargs` | 6 | 1% |

The second row is this sketch's, whole: a third of what is left. The first is the site's side of the same rule in
part - a body spliced there would not be pure for that caller, or its plan was withdrawn after a storm - and in
part the frames no CALL instruction makes (section 5), which no splice at a CALL reaches. And it changes what a
wrong bet costs: today a body sent down an arm it bet cold deopts the whole call and, sixty-four times later,
loses its plan for good; with this it would cost that one call an interpreted remainder.

What keeps it inside CAVEATS.md's promise - a real frame for every call that does anything observable - is one
rule: a call out of a spliced body to anything that might look at frames (a Python function not itself spliced, a
C function not on the list of those known not to) is a point where the body materializes first, and the
interpreter makes the call. So a body whose hot path calls out gains nothing from being spliced. That case is the
other half of item 4 - the callee's own entry, a real frame made cheaply - and the two together are the plan for
frames: splice what only reads, stores, tests and calls other spliced bodies; call the rest directly.

## 13. What the counting turned up besides

Timing the reordered reference counts meant running master beside it, pair after pair, and three things on
master showed that were not about branches.

**A function left deopting on every call, for good** (fixed: 96df65a). One master run of the HTTP server never
settled: 48,961 "compiles" in fifteen minutes where 608 is usual, and 7% slower. Then both trees' sql_render did
the same. `python paal/explore/stormcheck.py sql_render out.json` caught one: `BinaryBuilder.binary`, 190,000
deopts at one inlined call site, `storms` at its limit of four, and that site not among `despecialized`. With four
compile threads, two requests for one code object are served at once - a storm asks again every 64 deopts, and
the code goes on deopting all through the first compile - and they landed in the order they finished. The later
could be the staler: begun before the first one's code had run, it knew nothing of the site that code then
stormed at, put the inlined body back, and spent the last storm doing it. (The "compiles" were requests turned
away at the limit, one every 64 deopts.) Three of four settle runs met it that hour; none had in the scoreboard's
runs. Now a compile lands only if the metadata it began from is still what is attached, landings are one at a
time, and a dropped compile's request is asked again unless it was a storm. Sixteen of sixteen settle since, and
`paal/tests/test_stale_landing.py` makes two compiles finish out of order.

The same race without a storm - an older plan landing over a newer - could cost speed quietly, and I looked for
that in the scoreboard's cells: the optimizing tier on fixed master, three runs each, is 0.80 / 0.83 / 0.86x on
the HTTP server, 0.73-0.74x on marshal, 0.88-0.90x on json_stream and 0.94x on sql_render. Marshal may be 0.02x
better than its row; the rest is the scoreboard, and the HTTP server's cell moves by more from run to run than
the 0.02x section 1 gives - which is also why this section's first comparison misled me.

**The line a finished frame reports** (fixed: 013ece8) - docs/67's open item. `RERAISE 1` puts the frame's
instr_ptr back to the `lasti` its handler was given and unwinds on, and ceval hands the next handler out the same
`lasti` by reading the frame. Our landing pad handed it the RERAISE's own offset, so a frame left through a `with`
or an `except ... as e:` ended up in the cleanup: `tb_frame.f_lineno` was the `with` line, or None. Either engine,
either tier. Its test (`test_finished_frame_lineno.py`) loses its expected failure and gains three shapes.

**A test that asked more than the interpreter gives** (7405ee9). `test_threads_asking_while_classes_are_registered`
failed once in 144 runs under load: an `isinstance` against an ABC going from yes back to no. The interpreter does
that by itself, 8 runs in 288 with no JIT (`python paal/explore/abcrace.py`): `_abc._abc_subclasscheck` adds a
class it found nothing for to the negative cache as its last step, whatever happened since it looked, and a
registered class is never in the positive cache. That is a race in CPython 3.14t's `_abc.c`, worth reporting
upstream; our memory of answers repeats it faithfully and is no worse. The test now asks the interpreter before
blaming the memory.

Why the soak had not shown the first two: it had, the second (docs/67), and both depend on how far the compiles
have got when a round runs - on a quiet machine with four compile workers a module's soak compiles three times
what it did beside another soak. With that coverage one more known item shows every time: docs/65's
`test_generators.test_raise_and_yield_from`, a SIGINT pending at a `send` into a compiled generator delivered
after the generator instead of inside it. Still open; it is the next thing I would fix on master.
