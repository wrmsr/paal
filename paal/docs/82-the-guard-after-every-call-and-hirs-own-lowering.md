# 82 - The guard after every call; hir lowers and plans for itself

2026-11-19, the four hours after docs/81, on your reply to it: keep direct entries; the list of docs/81's section
10, "in particular can we remove more redundant guards?"; reference counts held longer where that saves traffic;
and "try to finish up the decoupling of hir and baseline once and for all, even if it results in a temporary perf
loss for hir".

Times are `x/hirvary.py --jobs 6 --repeat 6` on the idle container (medians of six processes a side, six at a
time; compare along a row, not with docs/81's alone-on-the-machine table).

## The short version

1. **Your two runs settle docs/81's two open questions** (section 1). On a clean run the M4 has hir ahead of the
   built-in tier and at 0.53 to 0.83 of the interpreter: the earlier table was that run. And the counters on your
   Zen 2 say what a line costs: a request takes an instruction-cache miss and a branch miss for nearly every
   line of generated code it passes through.
2. **The commonest guard is gone from every call** (section 2). `GuardNoFrameObject` followed every instruction
   that can run Python: 3,158 of them in http_ping's code, more than every other guard together. After Python
   ran, the code now forgets what it knew of its locals and reads each from the frame when next used; the guard
   stays where a local is a machine number, and once a trip on a loop's back edge. 3,158 -> 472; 5% fewer lines
   and instructions of generated code, a tenth less code; **http_ping 1.9% faster, marshal 1.3%, sql_render
   0.6%** - half what docs/81's rate predicted, and section 2 says why.
3. **hir lowers every instruction itself and plans for itself** (section 3). The built-in tier's lowering no
   longer runs any instruction of hir's code and its code generator is no longer run for hir's plans:
   `test_independence.py` is at **one name, from five**. The one is the object hir's lowering is built around,
   now only scaffolding - so "once and for all" is one step short, and section 6 says which.
4. **It cost what you said it might** (section 3). With only the plain forms hir was 9 to 17% slower. Three
   forms are back as instructions of hir's own - a tuple unpacked in line, an instance's `__call__` called as
   the function it is, a property's getter called directly - and at the end of the block the loss is **6.9% on
   http_ping, 8.3% on marshal, 5.4% on sql_render** against the commit that still has the embedded lowering.
   **And 21.6% on json_stream**, which I had left out of my timings and found in the closing benchmark: hir is
   behind the built-in tier there tonight. What is still plain is listed, by cost; it is hir's list now.
5. **Not done:** the reference-count work you named (section 2's end), and the last name.
6. **Validated** (section 4): CPython's own test suite under the JIT, 110 modules, with the hook and without, on
   the last commit: nothing differs. The suites pass. Two tests failed under load and pass alone; one of them is
   new, and section 4 says what it shows.

## 1. What you sent

**The M4 is answered.** Your clean run has hir at 0.53 / 0.69 / 0.76 / 0.83 of the interpreter on http_ping,
marshal, json_stream and sql_render, the built-in tier at 0.56 / 0.74 / 0.84 / 0.85: hir ahead on all four, as
here. The table that had it slower than the interpreter was that run - the diagnostics, on a checkout a day
older. (So my first answer was right for the M4 and my retraction of it, from what the same diagnostics cost on
this machine, was the mistake. docs/81 section 7 is closed.)

**And the counters say which fifty cycles.** `x/hirperf.py http_ping` on your Zen 2, a call of the workload
(thirty requests):

| | interpreter | built-in | hir |
|---|---|---|---|
| cycles | 35.0 M | 27.9 M | 24.3 M |
| instructions | 53.4 M | 29.5 M | 27.7 M |
| instructions a cycle | 1.52 | 1.06 | 1.14 |
| branch misses | 299 k | 310 k | 242 k |
| L1 instruction-cache misses | 282 k | 268 k | 242 k |
| front-end stalled cycles | 10.5 M | 12.4 M | 10.4 M |

A request under hir is 810,000 cycles, of which 350,000 with the front end stalled. It takes 8,100
instruction-cache misses - and passes through 8,900 lines of generated code (docs/81): **nearly every line of
generated code is a miss, once a request**, the code being twenty times the first-level cache. And it
mispredicts 8,000 branches, one a line again. A miss that the second-level cache answers and a branch found out
late are some fifty cycles between them. docs/81's rate was the right size and now has a reason; and the
reason says what else to count: the branches a request passes through, where they are taken.

## 2. The guard after every call

**A census first** (`./python x/hirguards.py http_ping`, 276 functions of hir's, at docs/81's last commit):

| guard | in the code | of which ask again what one before them asked |
|---|---|---|
| `GuardType` | 1,129 | 236 |
| `GuardGlobal` | 1,006 | 141 |
| `GuardClassVersion` | 322 | 2 |
| `GuardUnshadowed` | 270 | 73 |
| `GuardFunction` | 67 | 7 |
| `GuardIs` | 46 | 2 |
| all of those | 2,840 | 461 (and 29 asked twice with nothing between) |
| **`GuardNoFrameObject`** | **3,158** | |
| `CheckBreaker` | 1,114 | |

The guards of a type or a global that repeat an earlier one are a sixth of their kind, and each repeats because
Python ran in between - a watched type would remove them, and that is a design of its own. The one guard that is
more than all the others together is not about a value at all: it follows every instruction that can run Python
and asks whether what ran took this frame's object - through which alone it could have written one of the
frame's locals - and it leaves for the interpreter if so. What it protects is what the code *knows of its locals*.

**So the code now knows less, and asks nothing.** Where every local the lifter knows anything of is a reference
sitting in its slot, "Python ran" is answered by forgetting them (`_forget_locals`): each is read from the frame
when it is next used. A load, where the guard was a load, a test and a branch at every call with a leave block
behind it; and a local written through `f_locals` meanwhile is simply read - more faithful than leaving. What
the operand stack holds stays (nothing writes that), and an object a local was rebound away from under a borrow
stays alive (CPython keeps what `f_locals` overwrites: `f_overwritten_fast_locals`). Type facts were dropped at
every call already, so a local read again costs no guard it would not have had.

The guard is kept in two places:

- where a local is a machine number, or an object known to be one: read again it would be unboxed again;
- **once a trip, on a loop's back edge**: a loop header is lifted taking a local the loop does not store to be
  what it was on the way in, and a way round that forgot it (or read it again) must make that true - with no
  frame object, nothing wrote it. One guard a trip where there was one a call.

(My first version dropped the header's knowledge instead, for any loop that could run Python by the look of its
bytecode; `test_passes.py` caught what that cost - an unbox no longer hoisted out of a loop that never runs
Python at all. Where ways meet that each read the slot again, the block reads it: no phi of the readings.)

| http_ping | before | after |
|---|---|---|
| `GuardNoFrameObject` in the code | 3,158 | 472 |

| one request, generated code (`x/hirvary.py --one P "hir.lifting.lifter:REREAD_LOCALS=False\|True" foot`, at 3c7c49d, which has the switch) | the guard | locals read again |
|---|---|---|
| http_ping: lines / instructions / KB of code entered | 8,947 / 206,193 / 2,089 | **8,454** / 196,442 / 1,889 |
| sql_render | 2,858 / 256,303 / 405 | **2,719** / 242,495 / 361 |
| marshal | 1,557 / 107,969 / 362 | **1,478** / 101,942 / 335 |

| ms a call: median of six (least - most), `x/hirvary.py http_ping,marshal,sql_render --jobs 6 --repeat 6 "guard=hir.lifting.lifter:REREAD_LOCALS=False" "reread=hir.lifting.lifter:REREAD_LOCALS=True"` | the guard | locals read again |
|---|---|---|
| http_ping | 7.038 (6.990 - 7.242) | **6.905** (6.823 - 7.064), -1.9% |
| marshal | 3.279 (3.264 - 3.351) | **3.238** (3.196 - 3.245), -1.3% |
| sql_render | 4.136 (4.041 - 4.211) | **4.110** (4.001 - 4.162), -0.6% |

Five per cent of the lines and five per cent of the instructions of generated code, a tenth of the code - and
two per cent of the time, where docs/81's rate said three to four. **Half.** These were lines of a branch that is
never taken and a load that is always in cache: the cheapest lines there are. The rate is an average over what
a line usually holds; section 1 says to count taken branches beside it, and this is the first change that shows
why.

(Before it, kept for its numbers: every function in the engine's *observed* form - which reads the operand
stack again as well - is level with the guard: http_ping 8,948 lines / 206,297 instructions -> 9,099 / 213,229.)

**Not done of what you named:** the reference-count work - holding a reference longer, the traffic inlining
made redundant. The decoupling took the time I had meant for it. It is first on the list (section 6), with the
type and global guards that repeat.

## 3. hir lowers what it leaves as it is, and plans for itself

**Where it stood.** hir imported five names of the built-in tier's (docs/81 section 11), for its two shortcuts:
the built-in code generator run on every function up to where its plans are made, and its lowering embedded to
run every instruction the lifter leaves as it is - with those plans, which is where the fast paths were.

**What such instructions are** (two real programs, 666 functions, 3,136 of them): `LOAD_ATTR` 1,290, `POP_EXCEPT`
241, `COMPARE_OP` 219, `FORMAT_SIMPLE` 150, `PUSH_EXC_INFO` 146, `BUILD_STRING` 146, `BUILD_LIST` 142,
`BUILD_TUPLE` 106, `TO_BOOL` 89, `COPY_FREE_VARS` 88, `UNPACK_SEQUENCE` 83, `CALL` 74, `BUILD_MAP` 62,
`LOAD_SUPER_ATTR` 50, `DELETE_FAST` 47, `LOAD_FAST_AND_CLEAR` 42, and a tail of twenty kinds.

**hir's own rule for them** is `paal/hir/lowering/generic.py` (7deaacd). The frame is put in order, and the
instruction's recipe (paal.opinfo, which every engine shares) is run on it: inputs loaded from their slots, the
recipe's steps made one by one, outputs stored. Eleven instructions with shapes of their own - containers built
from a window of the stack, a compare, a sequence unpacked, `f(*args, **kwargs)`, a handler's bookkeeping,
`with`, the method form of a read - each have a rule. They are the built-in tier's *plain* forms, step for step,
with CPython's discipline (the stack and instruction pointers set before anything that can fail; a slot emptied
before what it held is given up). An instruction whose recipe the rule does not read refuses the compile; on the
real programs none does (http_ping: 274 functions by hir, as before).

**hir's own planning** is `runtime.compiling.plan_sites` (de3ce53): the planners in `paal.sites` asked directly,
for what the lifter has instructions for - a site's one known function, a builtin whose work is one step, an
instance called through its type's `__call__`, a C callable - and the cells its global reads go through. The
built-in code generator no longer runs on what hir compiles (hir's own test suite went from 3:51 to 2:56 for it).

**`paal/hir/tests/test_independence.py`: five names -> one.** What is left is `lowering._Lowering`, the object
the lowering was built around - and of it only scaffolding: the function's builder and frame, constants pinned,
the stack pointer's store, a generator's ends (yield, send, raise, reraise), a float's arithmetic, the entry's
checks, the way out to the interpreter, a traceback entry. No instruction of the graph is lowered by it and
nothing is planned by the built-in tier. **That last name is not gone: "once and for all" is one step short.**
It is fifteen small things to write in hir's own lowering, none of which is a fast path and none of which should
cost time; I ran out of block, not of road.

**What it cost, and what came back.** The plain forms are what the interpreter does; the plans were where the
built-in tier - and so hir - got its speed at these sites. Medians of six, against the embedded lowering
(`x/hirvary.py http_ping,marshal,sql_render --jobs 6 --repeat 6 "embedded=hir.lowering.generic:OWN=False"
"own=hir.lowering.generic:OWN=True"`, at 7deaacd, which has the switch):

| ms a call | embedded, with its plans | hir's own, plain forms only | ... with two forms back (7deaacd) |
|---|---|---|---|
| http_ping | 6.843 / 7.017 | 7.484 (**+9.4%**) | 7.477 (**+6.6%**) |
| marshal | 3.248 / 3.292 | 3.771 (**+16.1%**) | 3.557 (**+8.0%**) |
| sql_render | 4.086 / 4.068 | 4.796 (**+17.4%**) | 4.384 (**+7.8%**) |

(Two runs; each percentage is against the embedded column of its own run.) One request then executes from *fewer*
lines of generated code (http_ping 8,448 -> 7,721) and many more instructions outside it:

| one request, all instructions (`x/hirvary.py --one P "" foot`) | embedded | plain forms only | two forms back, own planner (de3ce53) | and getters called (cfb3135) |
|---|---|---|---|---|
| http_ping | 909,020 | 1,086,315 | 1,055,583 | 1,013,078 |
| sql_render | 1,680,209 | 1,895,073 | 1,782,432 | 1,742,168 |
| marshal | 489,546 | 555,876 | 521,739 | 519,811 |

Where they went, by C function (a scratch comparison of the two, a request each): unpacking through an iterator
where the plan had read a tuple in line; an instance's `__call__` through the type's slot, a bound method and a
second call (sql_render's `*args, **kwargs` wrappers, every one); a property's getter through the generic read,
the descriptor, a vectorcall and the eval hook; class calls through the runtime; compares and subscripts through
the object protocol; `super()` looked up.

**Three of those are hir's own instructions already:**

- `UNPACK_SEQUENCE` of an exact tuple or list, in line - CPython's own two shortcuts, in the rule (7deaacd);
- a call of an instance whose type's `__call__` is a plain function: the type asked after, and the call made as
  that function's, the instance its self (`CallPlans.dunder`, 7deaacd);
- a property's getter that the lifter does not splice: `ops.CallGetter` - the owner handed to the getter through
  its code's state, CPython's `LOAD_ATTR_PROPERTY` (cfb3135). The plain form only; the first version, which did
  the method form too, left a NULL out of the frame in observed code and a test caught it.

**Where it ends** - the last commit against the one that still has the embedded lowering, the two run turn
about in one run (`git worktree add W 7deaacd`, the built `_rt` copied in, then `./python x/hirvary.py
http_ping,marshal,sql_render --jobs 6 --repeat 6 "embedded=@W;hir.lowering.generic:OWN=False" final=`; medians
of six, least - most):

| ms a call | the embedded lowering and its plans | hir's own lowering and planning, three forms back | |
|---|---|---|---|
| http_ping | 6.824 (6.784 - 7.124) | 7.297 (7.168 - 7.477) | **+6.9%** |
| marshal | 3.245 (3.216 - 3.281) | 3.513 (3.432 - 3.583) | **+8.3%** |
| sql_render | 4.104 (4.031 - 4.165) | 4.326 (4.216 - 4.358) | **+5.4%** |

With section 2's gain the other way, hir ends this block about 5, 7 and 5 per cent slower than it began it.
**And the fourth program, which I had not been timing.** The closing benchmark, one process a column
(`./python x/hirbench.py real --columns 'ceval,opto,hir'`, at cfb3135):

| ms a call | interpreter | built-in tier | hir | hir at docs/81's end |
|---|---|---|---|---|
| http_ping | 9.27 | 7.78 (0.84x) | 6.94 (0.75x) | 6.84 (0.74x) |
| marshal | 4.73 | 3.33 (0.70x) | 3.35 (0.71x) | 3.07 (0.63x) |
| json_stream | 6.15 | 4.89 (0.79x) | **5.60 (0.91x)** | 4.48 (0.72x) |
| sql_render | 5.11 | 4.23 (0.83x) | 4.29 (0.84x) | 3.99 (0.78x) |

json_stream is a quarter slower (`x/hirvary.py json_stream --jobs 6 --repeat 6 "embedded=@W;..." final=`: 4.544 ->
5.688 ms, **+25.2%**), and hir is behind the built-in tier on it. All block I timed three programs, because
json_stream is slow to single-step, and took them for the four. One request of it runs 5,975 compares that the
built-in tier's plans had fast paths for. Those of two strs - 32 of the 46 such sites in its code - are CPython's
own shortcut in the rule since 6f960de (`COMPARE_OP_STR`: both exactly str, `_PyUnicode_Equal`); with it
json_stream is at **+21.6%** (4.632 -> 5.633). So most of it is something else - my reading, not measured: the
subscripts and truth tests by their operands' types, which the lifter used to leave to the built-in tier's fast
path and now reads as helper calls - and it is not fixed.

**So where hir stands tonight:** ahead of the built-in tier on http_ping only, level with it on marshal and
sql_render, behind it on json_stream. That is the price of the last name but one, paid before the forms that
earn it back are written.

**What is still the plain form, by what it costs** - the list of instructions to make, which is now nobody's but
hir's: a class called (its `__init__` entered, the record built in place); compares, truth tests and subscripts
by their operands' types; `super().name`; a method read off several types. Each was a plan in the built-in
tier's lowering; each is to be an instruction of the graph, where the lifter can see through it, not a fast path
inside an opaque one.

## 4. What was run

From snapshots of the committed tree, in the background, as DEVELOPING.md has it.

| the last commit to change code, cfb3135 | |
|---|---|
| the built-in tier's suite under hir (`paal/tests --engine hir`) | 424 passed, 237 skipped |
| ... with no hook | 403 passed, 258 skipped |
| hir's tests with `--direct-entries` | 317 passed |
| hir's tests with `--hir-refs 8` | 316 passed; `test_generators.py::test_a_number_stays_one_between_yields` failed (below) |
| **full soak, hir** | 110 modules, 0 differing (2 known), 11.6 min |
| **full soak, hir with no hook** | 110 modules, 0 differing (2 known), 11.5 min |
| the whole tree (`pytest paal`), alone | 3,540 passed; `test_late_retier.py::test_idle_waits_for_what_is_owed` failed (below) |
| quick soak, hir with direct entries | 24 modules, 0 differing (1 known) |
| quick soak, the built-in tier | 24 modules, 0 differing (1 known) |
| arm64 Linux under emulation (`x/a64`): the new `test_generic.py`, hir's loops and calls | 41 passed, 9 min |

| after it: 6f960de (two strs compared in the rule) | |
|---|---|
| hir's tests | 318 passed |
| quick soak, hir | 24 modules, 0 differing (1 known) |
| full soak, hir | 110 modules, 0 differing (2 known), 11.8 min |

| on the way | |
|---|---|
| 8651607 (locals read again): suite under hir; hir's tests with `--hir-refs 8`; quick soak; **full soak, hir** | 426 passed, 235 skipped; 303 passed; 24 modules, 0 differing; **110 modules, 0 differing, 12.6 min** |
| de3ce53 (hir's own lowering and planner): suite under hir, and with no hook; hir's tests with `--direct-entries`; quick soak; **full soak, hir** | 424 passed / 403 passed; 315 passed; 24 modules, 0 differing; **110 modules, 0 differing, 12.1 min** |

The full soak is what I was waiting for on the lowering: 110 of CPython's own test modules, three rounds each,
through a rule written that afternoon for every instruction hir leaves as it is - and nothing differs.

**What failed.**

- `test_generators.py::test_a_number_stays_one_between_yields`, in both `--hir-refs 8` runs since the planner
  changed, and three times out of three not when run alone. It asks for a generator's graph to have its multiply
  as a float instruction; in the failing runs the multiply is the helper's call (`Leaf BINARY_OP`) and the add
  beside it is typed - the lifter read the multiply's profile before the first tier had run it once. The lifter
  reads the profile as it goes, and it now starts sooner: it no longer waits behind the built-in code generator.
  In a test, at a threshold of one call. On http_ping at the ordinary threshold the share of executed bytecodes
  hir types went *up*, 93.0% to 93.7% (`x/hirweights.py http_ping`, 7deaacd against the last commit) - so I
  count it with the shape tests that compile too early under load (docs/81 section 13), and it is the same
  finding as there: what a function is compiled with depends on when.
- `test_late_retier.py::test_idle_waits_for_what_is_owed`, in the whole-tree run: a test of when an idle
  compile thread picks work up, by the clock. Alone, the file passes (2 passed); it failed once in docs/81's
  runs the same way.
- `test_stores.py::test_the_instruction_is_the_engines_own[clear]`, once, as ever.

**Not run:** macOS. `_rt` did not change this block (nothing to check for the non-Linux build).

## 5. What I got wrong

1. **The M4, the other way round.** docs/81 retracted "it is the diagnostics" because the same diagnostics cost
   ten to fifteen per cent *here*. On the M4 they cost the whole table. I generalised from the machine I could
   measure to the one I could not, in the act of apologising for guessing.
2. **The first version of section 2 was unsound, and I found out from a refusal, not from thinking.** Forgetting
   the locals at a call is right inside a block. At a loop's header the lifter had already taken each local the
   loop does not store to be what it was on the way in, and a way round that had forgotten one was let through
   in silence - the block going on to use what it no longer had the right to. One test's function was *refused*
   (a local read again is a different value from the one the header had), which is what made me read `_feed`.
   The second version cured it by having such a loop's header know nothing - and lost a hoisted unbox in a loop
   that runs no Python, which a second test caught. The third is the back edge's guard.
3. **The rate of docs/81 called this change at twice what it was.** Three to four per cent predicted, two
   measured. I wrote "I would not lean on fifty" three times in docs/81 and then leaned on it to decide what to
   build first. It was the right thing to build; the number was not why.
4. **`CallGetter` in the method form** left a NULL on the lifter's stack that the frame did not have, and
   observed code read the slot. `test_a_property_read_is_its_getters_body_on_every_way_out` caught it in the first
   full run; the instruction is the plain form's only.
5. **"Once and for all" is one name short.** I took the embedded object to be its instruction lowering. It is
   also the builder, the frame's bookkeeping and four terminators, and I counted those only when the instruction
   lowering was out and they were what was left.
6. **Nothing done on reference counts**, which you asked for by name.
7. **Three programs timed, four claimed.** Every table of this block has http_ping, marshal and sql_render;
   json_stream takes ten minutes to single-step and I dropped it from the footprints, then from the timings,
   then from my head. It is the one the decoupling hurt most - 25% - and I learned that from `x/hirbench.py`
   forty minutes before the end, after telling you "5 to 8%" in a status note. The timing rows do not need the
   stepping; there was never a reason to leave it out of them.
8. **One timing run with tests beside it** (the second of section 3's table: hir's tests on the two cache groups
   the timing did not use). Both columns had the same company; I would still not quote its third digit.

## 6. For you, and next

**The one thing to decide: the loss.** hir is now 5 to 8 per cent slower than it was this afternoon on three
programs and 22 per cent on json_stream (section 3), by your
leave, until the forms in section 3's last paragraph are instructions of its own. If that is more than you meant
by "temporary", 7deaacd has both lowerings under a switch (`paal.hir.lowering.generic.OWN`) and is the commit to
go back to; I would rather go forward - three forms came back in an hour and a half, and each one that comes
back as an instruction of the graph is one the lifter can splice, guard once and see through, which a fast path
inside the embedded lowering never was.

**Direct entries** stay, as you said. Not timed again this block; they should be, once calls are cheaper.

**Still waiting on you:** docs/81 section 9 (the `*args, **kwargs` wrappers as a splice). sql_render's wrappers
now reach the graph as calls of their `__call__` with the instance its self - which is where that splice would
start from.

**Next, in the order I would take it:**

1. The last name: the fifteen things `mirlowering.py` still takes from `_Lowering` (the builder and frame, the
   stack pointer's store, pinned constants, the four ends of a generator, a float's arithmetic, the entry's
   checks, the way out, a traceback entry), written in hir's lowering; then the lifter's dormant branches for the
   built-in tier's plans (`fused`, `planned`, `CallPlans.others`) go with it.
2. The plain forms, by what they cost (section 3) - **json_stream's first**: subscripts and truth tests by
   their operands' types, the compares that are not two strs; then a class called; `super().name`; a method
   read off several types. With all four programs in every timing.
3. Reference counts: a value loaded, looked at and released without a count; what a spliced body takes and gives
   back that its caller already holds. (`Release` and `LoadField` are a sixth of the lines: docs/81.)
4. The guards that repeat (461 of 2,840): a type that is watched rather than asked after each call - a design to
   put to you first, like the globals' watcher.
5. docs/81's leftovers: the nine bytes of stack pointer in every close; why a process is not its twin.
