# 79 - hir: its own calls, the generic leaf, and bodies that need not be pure

2026-11-18/19, the four hours after the two documents you asked for (`00-00-START-HERE...`, `DEVELOPING.md`): the
three items of docs/78's "next", in its order - calls as hir's own instructions, the generic leaf from
`paal/opinfo`, inlining without the purity rule.

Instruction counts are one request single-stepped on amd64 (`./python x/hirdiff.py <program>`), against the PGO+LTO
interpreter's build; the built-in tier's own count moves by half a per cent between runs of one tree, so a ratio is
good to about that. Every number has its command.

## The short version

1. **A CALL is an instruction hir lowers itself** - five kinds, by the site's plan - where it was the built-in
   tier's lowering under one of that tier's plans. Section 1.
2. **The generic leaf exists**: one translator from a recipe of `paal/opinfo` to an instruction of the graph, for
   the 50 opcodes whose recipe is one call. It is neutral in speed, as it should be - the helper is the same
   helper. **`_Host` is not out**: what still goes through it, and what each part needs, is section 4. Section 2.
3. **A spliced body need not be pure.** The purity rule existed because a body has no frame, so its only way out
   was the *caller* leaving and the interpreter making the whole call again. Now the caller's code goes on: the
   call's result is had another way - the call made after all, or, once the body has done something observable,
   the callee finished by the interpreter from a frame described by the graph and made on the spot (docs/73
   section 7's frame state with a parent, for one level) - and the code continues at a block of the graph. A body
   may store attributes, stand under a handler, take defaults, call a weak reference, ask an `isinstance` whose
   answer is known, be a property's getter, and come to an instruction it has no form for on one of its ways.
   Section 3.
4. **On the real programs that is mostly structure so far, and a per cent or two of speed.** Of the executed
   bytecodes, 91 / 88 / 85 / 86% are hir's own instructions (82 / 78.5 / 78 / 73% at docs/78); the built-in tier's
   spliced bodies under hir fell from 1.6% of http_ping's bytecodes to 0.4%.

   | one request | typed by hir, docs/78 | now | hir / built-in instructions, docs/78 | now |
   | --- | --- | --- | --- | --- |
   | http_ping | 82.0% | 91.4% | 0.968x | 0.949x |
   | marshal | 78.5% | 87.6% | 0.983x | 0.974x |
   | json_stream | 78.2% | 84.7% | ~0.97x | 0.96x (0.93-0.96x over five runs: the built-in tier's own count moves 3%) |
   | sql_render | 73.1% | 86.1% | 1.001x | 0.992x |

   (`./python x/hirweights.py <program>`, `./python x/hirdiff.py <program>`, at 5f4aa7e. Time: section 7.) I
   expected more from item 3 and say in section 3.4 why it is not there yet: on these programs the paths a body
   cannot take are not rare, they are once a request, and where a body stops is at a call - which a body still
   cannot make.
5. **Three things I got wrong**, each found by the four instruction counts before a commit, and one in my own
   tests. Section 5.

## 1. Calls

`paal/hir/ir/ops.py` ("calls"), `lifting/calls.py`, `lowering/calls.py`. A call is made with the frame in order
and its window - callable, self or NULL, arguments - in the frame's slots, through hir's own call-out and landing
pads (docs/78 section 3):

| instruction | when | how |
| --- | --- | --- |
| `Call` | no plan; `CALL_KW` | the runtime's general call (`paal_call_py`, `paal_call_kw_py`), which takes the window over |
| `CallKnown` | the site settled on one function (`paal.sites.calls.KnownCall`) | the frame pushed through the code's runtime state (`paal_call_known`), or with defaults bound (`paal_call_known_defaults`) |
| `CallC` | a C callable (`CCall`) | the C function called directly, CPython's `CALL_BUILTIN_*` / `CALL_METHOD_DESCRIPTOR_*`; the window lent |
| `CallBuiltin` | `len`, `bool`, `weakref.ref(x)`, `object.__init__` (a weakref called is `WeakrefGet`, section 3.2) | the one step in C; the window lent |
| `CheckBreaker` | after every one of them | the interpreter's look at the eval breaker as its CALL ends (signals raised at the call, a debugger arriving) |

What the graph knows is not asked again, which is the point of having them in the graph:

- a function that is a constant (a global definition behind its guard, a method read off a guarded type) is not
  asked whether it is a function, and its self slot is not asked whether it is empty. **Its code is still read at
  every call**: `f.__code__ = ...` keeps the function (docs/73's finding; `test_a_function_given_other_code_is_
  called_with_it`).
- a builtin function that is a constant, or a method descriptor on a receiver whose type the graph has guarded,
  is called by address with the one calling convention its `PyMethodDef` has - read at compile time. The built-in
  tier reads the callable's type, its flags and the receiver's type at each call.

Ownership is two rules. The runtime's calls *take* the window (moved into the callee's frame, or closed), on an
error too. C functions are *lent* it: what the stack owned is given up after the call by the graph's `Release`, and
constants and borrows by nothing - where the built-in tier loads, empties and closes every slot.

http_ping 0.968x -> 0.959x, marshal 0.983x -> 0.978x, sql_render 1.001x -> 0.995x.

## 2. The generic leaf

`paal/hir/lifting/leaves.py`, `lowering/leaves.py`, `ops.Leaf`. `paal/opinfo` says of an instruction: borrow these
inputs, call this helper, make a bool of its int or take its result as a reference, close those. For the 50 opcodes
whose recipe is only that, the lifter makes a `Leaf` - its inputs the graph's values, its result a value of the
graph - and one lowering rule reads the recipe. Not 50 lowerings; and a new opcode with such a recipe needs nothing.

- `x in y`, a truth test: the helper's int is a **flag** of the graph. `if x in xs:` makes no True or False and
  asks nothing again (`test_a_membership_test_feeds_its_branch_as_a_flag`).
- The owned inputs are given up by the instruction itself, after the helper, with the frame in order and each slot
  emptied first - as the interpreter's instruction does. My first version left them to `Release` after the
  instruction and was 0.3-0.9% *slower* than the generic instruction it replaced: a temporary that dies there took
  the slow path (the frame put in order again). Measured, changed, level.
- Not leaves, though their recipes qualify: instructions that write the frame's locals (`MAKE_CELL`,
  `COPY_FREE_VARS`: the lifter must follow them - leaving them out of `_generic` crashed a closure test within a
  minute); reads through a cache of the code's (`LOAD_GLOBAL`, `LOAD_ATTR`, `LOAD_DEREF`); `FORMAT_SIMPLE` (the
  built-in tier passes a str through inline); and any instruction the built-in tier has a plan for at that site.

Speed: none, and none expected. What it is for is items 3 and after: a leaf is an instruction a pass can see
through and a body will be able to hold.

## 3. Bodies that need not be pure

### 3.1 What was there

A body spliced into its caller has no frame. A guard inside it that missed made the **caller** leave - the
interpreter took the caller's frame at the CALL and made the call itself. That is right only if the body has done
nothing observable, which is the purity rule; and it costs the caller the rest of its run in the interpreter, which
is what the storm tool was showing: 16 of http_ping's 28 storms were spliced bodies whose other path was taken.

### 3.2 What is there now

`states.CalleeFrame`, `ops.Resumed`, `lifter._call` / `_body_instr` / `_frame_state`, `mirlowering._emit_resuming`,
`_rt`: `paal_hir_note_resume`, `paal_hir_finish_callee`, `paal_store_attr_*_keep`.

A frame state made inside a first-level body is still the caller's frame at the CALL, and now also carries the
callee's own frame as values: its every local, its operand stack, the instruction it has got to. A way out of the
body through such a state does not return the deopt sentinel. On a cold path it puts the caller's frame in order as
it stands *while the call is being made*, gets the call's result another way, gives up what the body held, and
jumps to a block of the graph - `Resumed`, then exactly what follows a call: `CheckBreaker`, the frame-object
guard - which meets the body's other ways out as any two ways meet. The caller never leaves its code.

"Another way" is one of two, by whether the body has done anything that can be seen (`CalleeFrame.done`):

- **Nothing yet: the call is made after all.** The runtime's call, on a window made for it; the callee's own
  compiled code runs it from its start. This is what the purity rule bought, without the caller paying for it.
- **Something (a store): the callee is finished from where it stands.** The runtime makes the frame the body
  never had - the interpreter's own function for a call's frame, then the locals, the stack, the instruction - and
  the interpreter runs the callee from there to its end. What the body did before is done once. Tracebacks,
  `sys._getframe`, handlers in the callee: the interpreter's, because it is the interpreter running a real frame
  (`test_a_callee_run_after_all_has_a_frame_of_its_own`, `test_a_traceback_through_...`).

In the graph the block the caller goes on at is reached by a branch that is never taken (`branch True body
resumed`); the real ways in are the body's ways out, which are not edges. Values it uses are the caller's from
before the call, so every way in is dominated by their definitions.

What a body may now be:

- **Under a handler.** Nothing of a spliced body raises in generated code - an instruction that would, leaves - so
  one under `try:` is as good as any. Your lazy value (`try: return self._v` / `except AttributeError: ...`): the
  read is the body, and where the attribute is absent the call is made after all.
- **Storing.** `self.x = v` in a body is one instruction (`StoreField`, its body form): nothing may run there, so
  the value it replaces is handed back and given up when the body ends (CAVEATS.md has the difference: it is freed
  a few instructions later, and a finalizer sees the caller's frame). From the store on, a way out is the second
  kind.
- **Partly untyped.** An instruction with no typed form on one way through the body ends that way - the call made
  after all, or the callee finished - while the other ways are code. At least one way must return as code.
- **Taking defaults.** `s.by(x)` for `def by(self, x, extra=1)`: the default is a constant; the guard on the
  function is on its version, which assigning `__defaults__` takes away (tested).
- **A property's getter.** The splice starts from a `LOAD_ATTR` as it does from a CALL: the read's one stack entry
  is the getter's argument, the guard is the type's version (a property is a data descriptor, and its getter
  cannot be assigned), for a class that does not answer attribute reads itself. Its way out is the getter called
  after all, through its code's runtime state (`paal_call_getter`, the built-in tier's `LOAD_ATTR_PROPERTY`).
- **Calling what runs nothing.** A weak reference called (`self._owner()`: `WeakrefGet`, typed outside bodies
  too), and `isinstance` where the answer is to be had without running anything (`IsInstanceKnown`: the type
  itself, or what the runtime remembers - the body's way out where it does not). With the getter as a body, your
  `return check.not_none(self.__ref())` is one body with no call left in it.
- **A body inside a body** stays as it was: pure, its way out the outer callee at the inner call - which composes,
  because the outer one can now say where that is.

### 3.3 Every bet has its check

A body that cannot go on once in a while is the splice working. One that cannot every time is a call made the
slow way, and nothing would say so - the caller no longer leaves, so its count of leaves no longer moves. So each
way out of a body is counted **as a leave of the caller's code is**, at the CALL, though the caller does not leave
(`paal_hir_note_resume`): 64 at one site and the engine's storm policy names the CALL, and the code is made again
with a `CallKnown` there (`test_a_body_that_never_goes_on_stops_being_spliced`,
`test_a_body_the_interpreter_keeps_finishing_...`). That is the policy every other speculation has; I tried a
laxer one first (section 5).

It has the weakness the storm policy has everywhere: 64 is a count, not a share. A body that goes on 99 times in
100 is given up after 6,400 calls as surely as one that never does. A share needs the count of the times it *did*
go on, which is a write on the hot path, in code many threads run. Not built; said here because this is the place
it will first matter.

### 3.4 What it did, and did not

Instructions per request against the built-in tier, commit by commit on http_ping (`./python x/hirdiff.py
http_ping`; hir's own count in thousands, which is steadier than the ratio):

| | hir / built-in | hir, thousands |
| --- | --- | --- |
| docs/78 | 0.968x | - |
| calls (8f1dbd5) | 0.959x | 942.6 |
| the leaf, keyword calls (c5d9145) | 0.961x | 940.6 |
| bodies that go on - first version, the interpreter finishing every way out (not committed) | 0.987x | 968.5 |
| ... the call made after all (not committed alone) | 0.959x | 939.5 |
| ... stores in bodies, the dear way out checked by the clock (not committed) | 0.970x | 953.5 |
| ... counted as a leave (ce84fba) | 0.954x | 940.4 |
| property getters (34f54b1) | 0.955x | 939.0 |
| weakref and isinstance in bodies, checked by the clock (not committed) | 0.966x | 948.4 |
| ... every way out counted (5f4aa7e) | 0.949x | 933.4 |

marshal went 0.978x -> 0.974x over item 3, sql_render 0.991x -> 0.992x.

The built-in tier's spliced bodies under hir went from 265 to 62 of a request's 16,665 bytecodes - hir splices
most of them itself - and its property splices from 138 to 104. Storms on http_ping: 28 -> 24 (`./python
x/hirstorms.py http_ping`); what they name has changed - 15 of the 24 are now hir's own bodies, counted and given
up, where 16 of the 28 were the built-in tier's.

Why the gain is one per cent and not ten, in order of confidence:

1. **The paths in question are not rare, they are once a request.** Every request makes new pipeline objects, and
   each lazy value's first use is a body's other way. About 60 times a request a body cannot go on, spread over
   sites that each miss once or twice (counted: `paal_hir_note_resume`'s own instructions in `x/hirdiff.py
   http_ping 400`). With the call made after all that costs a call - the same call the site cost once its storm
   had turned the splice off - so what is won is the sites whose hot way runs often enough between misses, and on
   this program a site's hot way runs two or three times a request.
2. **Where a body stops is at a call.** `./python x/hirwhynot.py http_ping`: of 412 splices not made, 162 stopped
   at a `CALL` in the body and 143 had no way through that returns - which is, nearly always, a call on the only
   way. A body cannot make a call: the callee's caller would have no frame. That is docs/73 section 7's lazy
   frame around a call-out *inside* a body, and it is not built.
3. A body that takes its other way is finished in the callee's compiled code *from its start*, or - after a store
   - by the interpreter. Neither goes on from where the body stood in compiled code; that needs the callee's code
   to have ways in (section 8).

So the reading I would stand behind: item 3 removed the reason bodies had to be pure and the cost to the caller of
a body being wrong, and the programs show a per cent of it because what their bodies need next is to call.

## 4. What is left of the built-in tier in hir

The import list is unchanged: two seams, ten names (`paal/hir/tests/test_independence.py`). Through them, as a share
of the bytecodes one request executes (`./python x/hirweights.py`):

| | http_ping | marshal | json_stream | sql_render |
| --- | --- | --- | --- | --- |
| generic, no plan | 3.0% | 4.7% | 3.9% | 7.1% |
| operator fast paths (`specialized`) | 0.7% | 0.5% | 4.1% | 1.3% |
| the built-in tier's spliced bodies, getters, constructors | 1.3% | 0.6% | 0.4% | 0.5% |
| builtin calls not typed (`isinstance`, `type` in observed code) | 0.1% | 0.7% | 0.0% | 1.0% |
| the rest (`__call__`, `super`, polymorphic method reads) | 0.2% | 0.1% | 0.4% | 0.7% |

Statically, of what hir compiles of http_ping: 1,561 generic instructions of 13,455 (`./python x/hirgeneric.py
http_ping`; 3,855 of 13,909 at docs/77). By opcode: `LOAD_ATTR` 597 (no profile, or a method form with no plan),
`JUMP_BACKWARD` 142, `POP_EXCEPT` 113, `COMPARE_OP` 109, `FORMAT_SIMPLE` 74, `BUILD_STRING` 72, `PUSH_EXC_INFO` 69,
`BUILD_LIST` / `_TUPLE` / `_MAP` 121, `UNPACK_SEQUENCE` 40.

What taking `_Host` out still needs, largest first:

1. **Generic attribute reads** through hir's call-out (the plain form is a recipe already but for its second
   output; the method form is the built-in tier's `_lower_load_method`).
2. **The recipes with a marker instead of a body**: `BUILD_*`, `UNPACK_SEQUENCE`, `COMPARE_OP`,
   `CALL_FUNCTION_EX`, `SET_FUNCTION_ATTRIBUTE` - each needs its marker read as the leaf reads a helper call
   (a variable number of operands).
3. **The back-edge's check** (`JUMP_BACKWARD`), `FOR_ITER`, the exception instructions (`PUSH_EXC_INFO`,
   `POP_EXCEPT`, `RERAISE`, `RAISE_VARARGS`, `WITH_EXCEPT_START`) and the generator ones (`YIELD_VALUE`, `SEND`,
   `RETURN_GENERATOR`): the terminators, and the ones that touch the thread's exception state.
4. **The plans still lowered by the built-in tier**: operator fast paths, its spliced bodies and getters, record
   constructors, `super`.

## 5. What I got wrong

- **Finishing the callee in the interpreter, for every way out.** That was the first version of item 3, and it is
  docs/73's picture. It made http_ping 2.3% *slower* (0.961x -> 0.987x): the interpreter was running, once a
  request per site, code that had been compiled calls. The fix is the distinction of 3.2 - the interpreter only
  where the call cannot be made again. Found by the four `x/hirdiff.py` runs before committing; it would have
  passed every test.
- **Checking the bet by the clock.** My first check on a body's ways out was a rate: 64 at a site within 2 ms.
  A site that misses once or twice a request never trips it, and there were sixty such misses a request: with
  stores in bodies http_ping went to 0.970x, with weakrefs and `isinstance` to 0.966x, each time from bodies that
  "worked" by that check and lost. Counted as leaves are, both came back and past (0.954x, 0.949x). The count has
  its own weakness (3.3), but it is the engine's one policy and not a second.
- **Tests that tested nothing.** `check`'s argument sets may be callables that *make the arguments*; I wrote
  callables as arguments (`(lambda: Acc(), 3)`), which passes a function where an object was meant - the function
  under test raised `AttributeError` compiled and interpreted alike, and the test passed. Seven cases in three new
  files, found when a graph showed a guard on a class where an instance should have been. They make their
  arguments now, and two of them then found nothing wrong - but I had been believing them.
- Small: a test's own `Lazy.made += 1` changed the class at every first use and so the caller's type guard (the
  "caller never leaves" assertion failed for a true reason that was mine); the shell killed itself on a
  `kill $(... grep hirdiff)` once (DEVELOPING.md section 6 has had this for a week).

One more, from the harness rather than the engine: `check` assumed a callee's profile stands still after the
session. A forced way out makes the interpreter call the callee, whose first tier goes on recording; a body run
"after all" by its own compiled code records nothing. The forced compiles work from one picture of each callee
now.

## 6. What was run

From detached snapshot worktrees with the built extension copied in (`DEVELOPING.md` section 3), while work went on.

| commit | what | result |
| --- | --- | --- |
| 8f1dbd5 (calls) | built-in suite under hir; hookless; quick soak hir | 426 passed; 405 passed; 24 modules, 0 differing |
| c5d9145 (the leaf) | built-in suite under hir; quick soak hir | 426 passed; 24 modules, 0 differing |
| ce84fba (bodies) | `pytest paal -n 20` | 3,494 passed, 2 failed: the virtual-timer test and the compile-workers count, both on DEVELOPING.md's list of what fails under load - soaks were running |
| | built-in suite under hir; hookless | 425 and 404 passed, the virtual-timer test failing in each |
| | `paal/hir/tests --hir-refs 8` | 272 passed |
| | quick soaks: hir, built-in, hir hookless | 24 modules, 0 differing, each |
| | full soak, hir | 110 modules, 0 differing (2 known), 14.7 min |
| | emulated arm64 (`x/a64`): the three new test files and `test_independence`; then `test_meeting_bodies`, `test_branching_bodies`, `test_stores`, `test_basics`, `test_objects` | 35 passed; 68 passed |
| 5f4aa7e (the last code) | `pytest paal -n 14` | 3,497 passed, 2 failed: the virtual-timer test, and one of mine (below) |
| | built-in suite under hir; hookless | 426 passed; 404 passed and the virtual-timer test |
| | `paal/hir/tests`; with `--hir-refs 8` | 275 passed; 274 passed and one of mine (below) |
| | quick soaks: hir, hir hookless, built-in | 24 modules, 0 differing, each |
| | full soak, hir | 110 modules, 0 differing (2 known), 13.5 min |
| | emulated arm64: `test_resumed_bodies`, `test_calls`, `test_leaves`, `test_builtin_calls`, `test_independence` | 42 passed, 19 min |
| | the thorough soak of ten modules alone, under hir: `test_weakref`, `test_property`, `test_descr`, `test_dataclasses`, `test_functools`, `test_collections`, `test_enum`, `test_class`, `test_contextlib`, `test_abc` | 0 differing (2 known), 3.2 min |
| | full soak, hir with no hook; full soak, the built-in engine | 110 modules, 0 differing (2 known), each (15.5 min, run together) |

The two of mine: shape assertions (`'CallKnown' not in graph`) on functions the cases before them had run down
their bodies' other ways. Those are counted against the call site now, and under the whole tree's test order, or
with reference counts held (more calls), the site had been given up before the assertion looked. Code of their own
(37ba255); both files then pass twice under `--hir-refs 8`. It is docs/78's lesson a third time - a test that shares
a code object shares its counts - and this block added a new thing to share.

The runtime: `rt.cc` and `helpers.cc` compile with `-U__linux__ -fsyntax-only` under `-Wall -Wextra -Werror`, and
build for aarch64 (the emulated runs use that build).

The virtual-timer test (`test_a_virtual_timer_never_fires_after_its_handler_disarmed_it`) failed in five of the
six loaded runs above. Alone it passes six times of six, on this tree and on the tree from before this block
(93a1c7b); run beside `test_compile_workers.py` with four workers on an otherwise idle machine it fails about every
other time on both (2 of 4 here, 2 of 3 there). So it is not this block's, and it is not "now and then" either: any
other process with compile threads next to it is enough. It is the one DEVELOPING.md calls unexplained, and still is.

Not run: macOS. The whole of `paal/hir/tests` under emulation (the families touched: 145 tests). A storm of a body's ways out in a
session with no hook (the count goes through the session's code-state lookup, which is published for such sessions
too - by reading; the hookless suite passes, but the storm tests run hooked). `bench glue|glue2|game|numeric`, `x/asyncbench.py`.

## 7. Timings

`./python x/hirbench.py real` at 37ba255 (5f4aa7e's code), the machine otherwise idle, each column a process of its
own; milliseconds a call of the workload, and against the interpreter (PGO+LTO):

| | interpreter | built-in tiers | hir | hir, no hook |
| --- | --- | --- | --- | --- |
| http_ping | 9.35 | 7.60 (0.81x) | 7.23 (0.77x) | 7.79 (0.83x) |
| marshal | 4.92 | 3.28 (0.67x) | 3.15 (0.64x) | 3.34 (0.68x) |
| json_stream | 6.22 | 4.83 (0.78x) | 4.63 (0.74x) | 5.00 (0.80x) |
| sql_render | 5.09 | 4.25 (0.83x) | 4.11 (0.81x) | 4.21 (0.83x) |

Against docs/78's table (same command, same machine, a day apart; the interpreter's column moved by 0.2-1.6%):

- **hir under the hook**: 7.21 / 3.25 / 4.62 / 4.09 then, 7.23 / 3.15 / 4.63 / 4.11 now. marshal is 3% faster; the
  other three did not move. The instruction counts said 1-2% and the clock agrees with "little".
- **hir with no hook**: 8.15 / 3.62 / 5.04 / 4.20 then, 7.79 / 3.34 / 5.00 / 4.21 now: http_ping 4% and marshal 8%
  faster. I did not look for why; the likeliest reason is that calls made by hir's own instructions reach the
  runtime's frame push directly where the built-in tier's lowering under a plan did not always (a guess - not
  measured).
- hir is ahead of the built-in tiers on all four by 3-5% (2-4% at docs/78).

Not retaken: `x/asyncbench.py`, the glue, game and numeric suites.

## 8. Next

In the order of docs/77, as it stands:

1. **The call-out from inside a body**: the callee's frame made lazily around a call that is not spliced (docs/73
   section 7's "lazy frame-materialization point"), from the same `CalleeFrame` - the description exists; what is
   missing is making the frame, calling with it as the caller, and taking it down again without the interpreter.
   By 3.4 that is where the programs' bodies stop (305 of 412 on http_ping).
2. **Constructors as hir's own splices** (the splice started from a class called), and the rest of what the
   built-in tier still splices under hir: with 1, its spliced bodies are no longer asked for and seam 1 is
   planning only.
3. **Seam 2**: section 4's list, attribute reads first.
4. **The passes** (docs/73 M4). With calls, leaves and stores in the graph there is now something for guard and
   load elimination to work across: the `sum_totals` probe is the gate.

*(2026-11-19, after this was read: the first of the two below is answered. docs/72 section 7's three questions -
yes to the trust rule as written there; a directly entered function is not counted, and `call_stats=True` takes
today's path; a temporary `install(direct_entries=True)` until a full soak under both engines and an M4 run, then on
and the switch gone. Ways in other than the start: deferred until the start-only entry has numbers. The second is
answered too: a body's ways out are to be judged by share, measured by a **counting version** of the caller compiled
on demand - at a site's storm, instead of giving the splice up at once, the function is compiled with counters at
that site, swapped in for a window, read, and the splice kept or dropped on what they say. Nothing is counted in
settled code. Not built.)*

Yours to decide, not mine to start:

- The callee-made frame for calls that stay calls (docs/72 section 7, three questions) - and, the same question
  from the other side: whether a function's compiled code should have **ways in** other than its start, so that
  a body that cannot go on is finished in compiled code from where it stood. hir has the mechanism for generators
  and handlers (`Dispatch`); a way in per place a body can stop is new compiled code per callee.
- Whether a body's ways out should be judged by share and not by count (3.3), given what the count costs.
