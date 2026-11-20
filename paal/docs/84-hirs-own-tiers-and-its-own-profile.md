# 84 - hir's own tiers and its own profile

2026-11-20, on your word after docs/83: "I want to fully decouple hir from baseline, I want hir to be free to
control and implement and deprecate and remove its own profiling desires ... Refusals go to interpreter, never rope
in baseline ... try to keep the code structure of hir clean and extensible ... centralization of concerns ...
minimizing for example the number of files/places in code I'd have to touch to wire up a new kind of profiling."
The order agreed: tiers as policies, hir's own profile and first tier, refusals; then the built-in engine as one
engine among others; then the interpreter's specialization as a hint. Each timed on all four programs.

Times are `x/hirvary.py --jobs 6 --repeat 6` on the idle container (medians of six processes a side; compare
along a row).

## The short version

1. **A hir session is hir's alone** (sections 1, 4). Every compile is its own: a first tier that records, the
   optimizing tier made from what was recorded. What it cannot compile goes to the interpreter, or keeps its
   first-tier code - never to another engine. The built-in engine is one engine among others, loaded when a session
   asks for it: **a hir session loads no module of `paal.baseline`**, and a test in a process of its own checks
   that.
2. **Profiling is one mechanism** (section 2). A *probe* is one kind of profiling in one module: which
   instructions it watches, how many words it keeps, the code that records, how the words read back. The lifter
   has one hook, the graph one recording instruction, a code object one store. **A new kind is one module and its
   name in a list** - a test adds one in a class. The counting compile of docs/81, which had been wired through
   six files, is a kind now.
3. **Tiers are a table** (section 3). A tier is a policy: made from the profile or not, from the interpreter's
   hints or not, which kinds its code records, when and what is next. The engine goes by the table; a test puts a
   third tier between the two and a function goes through all three.
4. **The interpreter's specialization is a hint** (section 5): operand types read off 26 specialized opcodes,
   there before anything of ours has run. The first tier is typed from them - until one is wrong: then it is made
   again from nothing before any tier is made from its profile, because code that leaves does not record what
   the execution went on to do.
5. **What it cost** (section 6): nothing that the measurements show. Settled, against hir on the built-in first
   tier: http_ping 0.991x, marshal 1.012x, json_stream 0.998x, sql_render 1.010x. Warming up - the first 300
   calls from a cold process - the same within 1 to 2%. hir's first tier compiles as fast as the built-in one
   and is a sixth smaller. The hints, measured on and off, make no difference on these four programs. The loss
   stays what docs/82 measured.
6. **It works** (section 7): three validation rounds. The last, on the final commit: the whole tree (3,589
   passed), hir's tests with direct entries and under reference counting (365 each), the shared suite under hir
   with and without the hook, emulated arm64, and soaks of hir, hir with no hook, hir with direct entries and
   the built-in engine - nothing failing, nothing differing. Full soaks (110 modules) of hir, hir with no hook
   and the built-in engine ran on the round before it, clean. That round also found one real bug, in the hints
   (section 5), which the last round is for.
7. **Not started, as before:** the performance block (docs/82 section 3's list; json_stream first).

## 1. What a session is now

```
a function gets hot          -> first tier:      every instruction as itself (typed where the interpreter
(interpreter, counted)                           already knew), every kind of profiling recorded
its code has run 8 times     -> optimizing tier: made from what was recorded; records nothing
its code keeps leaving       -> the same tier again, with the instruction that kept leaving lifted as itself,
                                or the frame taken to be looked at, or a spliced site's executions counted
... past what that answers   -> back to the first tier, for good, with nothing asked of the frame
```

Where a function goes when a compile cannot be made:

| | before | now |
| --- | --- | --- |
| the first tier refuses it | (the built-in first tier's refusal) the interpreter | the interpreter |
| the optimizing tier refuses it | the built-in optimizing tier; failing that, built-in first-tier code | it keeps hir's first-tier code |
| its optimized code storms past `MAX_STORMS` | the built-in optimizing tier | hir's first tier, settled |
| a compile raises what it should not | the built-in optimizing tier, the error kept | as a refusal, the error kept |

`engine.refused`, `engine.errors` and `engine.by_tier` say what happened; `./python x/hirrefused.py <program>`
prints them for a workload. On the four programs nothing is refused.

## 2. Profiling: a probe is a kind, whole

`paal/hir/profiling/`:

| module | what it is |
| --- | --- |
| `profile.py` | `Profile`: what the lifter asks - `read(probe, offset)` - whoever answers |
| `probes.py` | `Probe`: `watches(instr)` (which operands, or none: a count), `words(instr)`, `record(emitter, operands, address)`, `read(words, lookup)`. `@kind` registers one |
| `kinds/` | the kinds there are, one module each: `operand_types` (thirteen opcodes), `receivers` (LOAD_ATTR: two types, or a class itself), `callees` (CALL, CALL_KW), `executions` (a count, where a compile asks) |
| `store.py` | a code object's words: handed out once, never moved, kept with every compile of the code |
| `recording.py` | `Record` (the one graph instruction that records) and its lowering; `Recorder`, the lifter's hook, called at every instruction |
| `emitting.py` | what recording code is made of: the type of a value, the one-word "one thing or several" machine |
| `reading.py` | a store as the lifter's `Profile`; and `SiteReadout`, the one place hir's answers are put in the shared planners' terms |
| `hints.py` | the interpreter's specialization as a profile (section 5) |

What you touch to add a kind of profiling: **one new module in `kinds/` and one line in `kinds/__init__.py`**.
The first tier records every kind unless its policy says otherwise, so that is all it takes to have it
recorded; whatever wants the answer asks `profile.read(TheProbe, offset)`. `test_profiling.py` does it for a
count of loop trips, in a class of eighteen lines. Before, the built-in tier's recording of one more thing meant
its site list (`paal/feedback.py`), its buffer layout (`baseline/codegen.py`), its emission (`baseline/lowering.py`)
and its readout (`feedback.py` again).

What a site costs. In line there is only the test that the word already holds what is seen now - a load, a
compare, a branch not taken. A word that changes does so in the runtime, in four helpers shared by every site
(`paal_profile_seen`, `_seen_two`, `_callee`, `_owner`); nothing writes a word that would not change (many threads
at one site do not trade its cache line); and an operand whose type the compile knows - a constant, a machine
number - is recorded by the compile and has no code. First cut, the machines in line: 164 to 532 bytes a site.
Now (`x/hirtier1cost.py`, section 6): 78 to 127.

The counting compile of docs/81 - "make this function again to count how often these spliced sites run" - was
its own instruction (`CountSite`), its own lowering, its own buffer class, a parameter through `generate` and the
lowerer, and a field of the spliced-sites record. It is `kinds/executions.py` now: the engine asks for that kind
at those sites (`Recording.only`) and reads the counts from the store. An optimizing compile that records one
thing at a few places is the same mechanism as a first tier that records everything everywhere.

The whole package is 1,077 lines in thirteen files (`wc -l paal/hir/profiling/*.py paal/hir/profiling/kinds/*.py`);
the largest is 147.

## 3. Tiers: a table of policies

`paal/hir/runtime/tiers.py`:

```python
FIRST = Tier(name='first', kind='hir_first', speculates=False, hints=True, records=None,
             promote_after=8, then='optimizing')
OPTIMIZING = Tier(name='optimizing', kind='hir', speculates=True, hints=False, records=frozenset(),
                  promote_after=0, then=None)
```

`speculates`: made from the profile - typed forms, calls planned, bodies spliced, globals held constant.
`hints`: where not, it may be made from the interpreter's hints. `records`: the kinds its code records (`None`:
every kind). `promote_after`, `then`: when the runtime asks about the function again, and which tier it goes to.

One compiler serves them. What one compile is made from is one record, `runtime.compiling.Inputs` - it was
nine keyword arguments repeated on three functions - and the engine (`runtime/engine.py`) is three steps: nothing
attached, the entry tier; something to answer in the tier it is in (`_review`: the storm and counting logic, as
it was), that; else the next tier, carrying what the function's history says (`observed`, instructions lifted as
themselves, sites settled). `made_from(md)` makes the same compile again from a function's metadata - the test
helper and eight tools in `x/` each did that by hand, with a scan of the heap for the dicts it ran with.

(`paal/hir/profiles/` is gone: next to `profiling/` it was one package too many. The profile interface is
`profiling/profile.py`; the logic of what a site can be typed as, given a type, is `lifting/plans.py`, with the
rules that use it.)

`test_tiers.py` adds a tier between the two - made from the profile like the optimizing one, recording one kind
like the first - by putting it in the table, and a function goes `hir_first -> hir_warm -> hir`.

## 4. The built-in engine is an engine

What the runtime did with a request when no engine was installed - baseline compile, tier-up from recorded
feedback, storms, waiters, landing - was the runtime's own code, and it imported both built-in compilers
whichever engine a session ran. That logic is `paal/baseline/engine.py` now (`BuiltinEngine`), moved as it was;
the registry names it (`paal/engines.py`); the runtime fetches it when the first request of a session that named
no engine needs it. `paal/runtime.py` imports nothing of `paal.baseline`.

`test_independence.py` had left the runtime out of its walk. Nothing is left out now: nothing hir imports
reaches `paal.baseline`; and a hir session in a process of its own, having compiled its functions from their
profiles, has no `paal.baseline` module in `sys.modules`.

`paal/baseline` can now be deleted without touching hir or the runtime: what goes with it is the `'builtin'`
entry in the registry and the default engine of a session that names none.

## 5. The interpreter's specialization, as a hint

`paal/hir/profiling/hints.py` reads what CPython's specialized forms say of a function's operands off its
bytecode - every thread's copy; what those that say anything agree on. 26 forms whose opcode names builtin types:
23 that say their operands' (`BINARY_OP_ADD_INT`, `COMPARE_OP_FLOAT`, `TO_BOOL_LIST`, `BINARY_OP_SUBSCR_LIST_INT`,
...) and a loop's three (`FOR_ITER_LIST`, `_TUPLE`, `_RANGE`), said of its `GET_ITER`. Forms that guard on a type's
or a function's *version* are left alone (docs/83's conversation: this build cannot turn a version back into the
object). With the hook installed these are specialized as without (`x/specunderhook.py`); the forms the hook
withholds are not among them.

It is one more `Profile`, and the first tier's policy says it may be made from it. Nothing needs it: with no
hint the compile is made from nothing.

**A hint is taken until it is wrong.** I had written, in the module's first docstring, that hinted code "recorded
the truth before it left". The test I wrote to show it showed otherwise: interpreter warmed with ints, first
tier typed for ints, floats run - and the compare still read back as two ints. A guard that fails leaves for the
interpreter, which finishes the call; nothing after that point records, and a guard hoisted out of a loop leaves
before the loop's sites have run at all. So the profile of hinted code that has left leans the hint's way, and
an optimizing tier made from it would be typed for ints and find out by storm, a site at a time. The rule now
(`engine.compile_one`): first-tier code made from hints that has left even once is made again in the same tier
from nothing, runs that long again, and only then is the next tier made. A function sent back to the first tier
for good takes no hint.

**And a compile made from hints that cannot be made is made again from nothing.** The full validation found
this one: a test of the shared suite whose function assigns seventy locals `i + k` in a loop. Hinted, each is a
machine number carried round the loop - more values across one edge than the back end's parallel move takes
(64) - the compile died, and a function the first tier compiles from nothing in half a second was the
interpreter's for good. A guess must not cost a function its tier (`engine._cannot`).

## 6. What it cost

**Settled.** `./python x/hirvary.py http_ping,marshal,json_stream,sql_render --jobs 6 --repeat 6 "before=@W83;"
"after=@W84;" "nohints=@W84;hir.runtime.engine:HINTS=False"`, with `W83` a worktree of `81d4549` (hir on the
built-in first tier) and `W84` of `4417f38` (the switch `HINTS` was in the tree from `7b06af9` to `08c9397`, for
this); ms a call, medians of six processes:

| | before | after | | hints off | |
| --- | --- | --- | --- | --- | --- |
| http_ping | 7.308 | 7.241 | 0.991x | 7.105 | 0.972x |
| marshal | 3.556 | 3.597 | 1.012x | 3.588 | 1.009x |
| json_stream | 5.526 | 5.517 | 0.998x | 5.526 | 1.000x |
| sql_render | 4.299 | 4.342 | 1.010x | 4.281 | 0.996x |

All inside what six processes resolve (docs/83 needed twelve to tell 1% from nothing). Settled code is the
optimizing tier's, made from a profile with the same content as before; it should not have moved, and has not.

**Warming up.** `./python x/hirwarm.py <program> --repeat 3 "before=@W83;" "nohints=@W84;hir.runtime.engine:HINTS=False"
"hir=@W84;"` (`W84` = `08c9397`): cumulative seconds after N calls of the workload from a cold process, medians
of three; and what a call costs by then (the mean of calls 301 to 320, ms).

| | | 3 | 30 | 300 | then |
| --- | --- | --- | --- | --- | --- |
| http_ping | interpreter | 0.030 | 0.280 | 2.784 | 9.3 |
| | built-in engine | 0.037 | 0.341 | 3.275 | 10.5 |
| | hir before | 0.052 | 0.354 | 3.221 | 10.3 |
| | hir, hints off | 0.036 | 0.358 | 3.258 | 10.5 |
| | hir | 0.036 | 0.349 | 3.225 | 10.2 |
| marshal | interpreter | 0.165 | 0.294 | 1.568 | 4.7 |
| | built-in engine | 0.261 | 0.422 | 1.994 | 7.2 |
| | hir before | 0.203 | 0.381 | 1.958 | 5.7 |
| | hir, hints off | 0.217 | 0.373 | 1.963 | 5.5 |
| | hir | 0.209 | 0.369 | 1.968 | 5.5 |
| json_stream | interpreter | 0.019 | 0.188 | 1.855 | 6.2 |
| | built-in engine | 0.024 | 0.243 | 2.374 | 9.8 |
| | hir before | 0.037 | 0.238 | 2.418 | 8.9 |
| | hir, hints off | 0.023 | 0.237 | 2.363 | 7.3 |
| | hir | 0.023 | 0.241 | 2.395 | 7.3 |
| sql_render | interpreter | 0.020 | 0.156 | 1.550 | 5.0 |
| | built-in engine | 0.026 | 0.216 | 1.936 | 6.0 |
| | hir before | 0.046 | 0.219 | 1.929 | 5.5 |
| | hir, hints off | 0.025 | 0.217 | 1.907 | 5.5 |
| | hir | 0.026 | 0.216 | 1.901 | 5.5 |

Three things in it:

- hir's own first tier warms as the built-in first tier did under it: within 1 to 2% at 300 calls on all four,
  and 15 to 20 ms quicker over the first three calls - the built-in tiers are no longer imported.
- The hints change nothing here. They are taken - in 134 of http_ping's 278 first-tier compiles, 335 of
  marshal's, 37 of json_stream's, 107 of sql_render's - and almost never wrong (2, 1, 0, 0;
  `./python x/hirrefused.py <program>`). But what they type is arithmetic, compares and subscripts on builtin
  types, in code that leaves the first tier after eight entries; these programs' time is attribute reads and
  calls, whose forms guard on versions and are not read. I have left them on: it is one field of the first
  tier's policy. Where they should show is a numeric loop in a function entered once.
- **Every engine is behind the interpreter for all 300 calls**, by 0.35 to 0.5 s, and a call still costs more
  than the interpreter's at call 300 (http_ping settles at 7.2 ms against these 10). That is not this step's -
  the built-in engine has it too, and docs/76 said it of asyncio - but it had not been measured on these four,
  and `x/hirwarm.py` now does. It is compile throughput and what the hook costs interpreted code meanwhile.

**The first tier itself.** `./python x/hirtier1cost.py json_stream` (81 functions, one thread, the compiler
interpreted; the second of two rounds):

| | compile | code |
| --- | --- | --- |
| the built-in first tier | 8.9 s | 644 KB |
| hir's first tier | 8.6 s | 542 KB |
| ... with nothing recorded | 6.7 s | 432 KB |

and what each kind adds, `./python x/hirprobesize.py json_stream`: callees 31 KB (107 bytes a site, 306 sites),
operand types 50 KB (127 a site, 408), receivers 28 KB (78 a site, 371). The first cut, with the state machines in
line at every site, was 158, 65 and 64 KB - 382 KB of recording on 431 of code.

**Where functions end up** (`./python x/hirrefused.py <program>`): http_ping 275 in the optimizing tier;
marshal 74, and 517 that stay in the first tier - compiled, never entered eight more times; json_stream 83;
sql_render 126 and 83. Nothing refused but one function of marshal's the first tier cannot compile (the
built-in first tier could not either). marshal's 517 are the reason the first tier's code is not an
afterthought.

## 7. What was run

From detached snapshots, as always. Three rounds:

| | `b75bde0` (the tiers) | `6b3f1e2` (everything; full soaks) | `aee6671` (after the fix below) |
| --- | --- | --- | --- |
| the whole tree, `pytest paal -n 40` | 3,583 passed | 3,588 passed | 3,589 passed |
| hir's tests, `--direct-entries` | 359 passed | 364 passed | 365 passed |
| hir's tests, `--hir-refs 8` | 358 passed, 1 failed (a) | 364 passed | 365 passed |
| the shared suite, `--engine hir` | 398 passed, 263 skipped | 397 passed, **1 failed** (b) | 398 passed, 263 skipped |
| the same, `--hookless` | 387 passed, 274 skipped | 386 passed, **1 failed** (b) | 387 passed, 274 skipped |
| emulated arm64 (`x/a64/run.sh`) | 119 passed | 151 passed | 119 passed |
| soak, hir | quick: 24 modules, 0 differing | **full: 110 modules, 0 differing** | quick: 24, 0 |
| soak, hir with no hook | quick: 24, 0 | **full: 110, 0** | quick: 24, 0 |
| soak, the built-in engine | quick: 24, 0 | **full: 110, 0** | quick: 24, 0 |
| soak, hir with direct entries | quick: 24, 0 | quick: 24, 0 | quick: 24, 0 |

(a) `test_a_number_stays_one_between_yields`, the shape test of section 8: fixed before the second round.

(b) `test_debugging.py::test_a_back_edge_deopt_resumes_at_the_jumps_extended_arg`: the seventy-local function
of section 5. A finding, not a flake - it failed the same way with and without the hook - and the reason for the
third round.

The shared suite runs 16 fewer tests under hir than before: those looked at the built-in first tier through a
hir session (its code's kind, its feedback buffer, the built-in optimizing tier compiled from it) and are in the
skip list, each read by its failing statement. hir's own recording has `test_profiling.py` (10 tests),
`test_tiers.py` (7), `test_hints.py` (7), and `hir.testing.check` now holds every function it is given to the
interpreter as first-tier code too - from nothing, and from the hints as they stand, which a test's other
arguments prove wrong.

## 8. What I got wrong

- **The store a test's code wrote into was freed under it.** `hir.testing.check` compiled first-tier code with a
  fresh store and kept nothing of it; the code's addresses outlived the memory, and 37 tests failed or crashed.
  The compile itself keeps the store its code writes into now (`records_into`), whoever made it.
- **"Recorded the truth before it left"** (section 5): written before it was tested, and false.
- **One leave made a frame "looked at" for good.** My first cut of the hints rule carried `observed` into every
  later tier from a single leave at a frame guard. Whether a frame is looked at is a storm's to say; I caught it
  reading a known flaky test's failure and asking what my change would do to it.
- **Known calls silently stopped being planned.** The shared planner takes "no resolver" to mean "no call target
  can be vouched for"; I passed none, since hir's profile had resolved its targets already. Three tests that ask
  for a `CallKnown` said so.
- **The recording was 89% of the first tier's code** on the first cut (382 KB over 431). I measured it only
  because the compile-time tool was already there; measure a new kind's bytes a site (`x/hirtier1cost.py`)
  before believing it is cheap.
- **`test_a_number_stays_one_between_yields`**, on the list of tests that fail now and then: it read the graph
  of a function whose code the tests before it force every way out of. DEVELOPING.md has said for a month that a
  shape assertion belongs on code of its own; it has that now.
- **I committed past a failing test.** The suite's output went through `tail` and the gate looked only at mypy
  and ruff; the commit's message said "365 passed" and one had failed (a test that counted one attempt where
  there are now two). The next commit says so. A count quoted in a message is grepped from that run's own last
  line before the commit now.
- **I edited the tree a timing run was running from.** `x/hirvary.py`'s unlabelled variant runs the working
  tree; I started 36 minutes of timing that way and went on with a refactor, and a process started between two
  edits failed to import. The run died eight minutes in, without a word (its children's stderr is discarded).
  Every variant of a long run is a snapshot now, as validation's always were.

## 9. For you, and next

Waiting for you:

1. **The performance block**, as before: docs/82 section 3's list, json_stream first. Not started.
2. **`paal/baseline` can go when you say.** hir and the runtime no longer know it. What would go with it: the
   `'builtin'` entry in the registry and the default engine of a session that names none; `paal/tests`, which is
   mostly that engine's suite (hir runs 398 of its 661 tests); and `paal/rote`, which lowers through the built-in
   tier's lowering - or rote gets the treatment hir got. Your call, and not a small one.
3. **docs/81 section 9** (`*args/**kwargs` wrappers spliced): still open.

For the performance block, things this step leaves as policy rather than decisions:

- The first tier is promoted after 8 entries - the built-in tier's number, inherited, never measured for hir.
- The first tier holds nothing constant and plans no calls: a global is looked up, a call is a call. 517 of
  marshal's functions live there.
- The hints read 26 forms. The ones glue code would want - attribute reads, calls - need a candidate type to
  check a version against (docs/83's conversation: a method's `self` is a candidate one could look up). Not
  built.
- Warming up costs more than the interpreter for 300 calls (section 6).
- **Every way out of typed code gives each local held as a number its object** - so n such locals and m ways out
  are n x m boxings in the code. The seventy-local function, with the back end's limit lifted to see: 1.6 MB of
  code and 28 s of compile for one function (0.5 s and 34 KB from nothing). The limit is what stops it today,
  and it is the lifter's to fix - a bound on how many locals are held as numbers at once, or the boxing shared
  between ways out. It was there before this block, in the optimizing tier; the hints bring typed code to the
  first compile of every function, so it is now met sooner.

And on structure: `lifting/lifter.py` is 2,200 lines and `lowering/mirlowering.py` 1,500. I did not restructure
them in this block; what was added lives beside them, not in them (a hook of three lines in the lifter, nothing
in the lowering). If you want hir more hackable there, they are the next candidates.
