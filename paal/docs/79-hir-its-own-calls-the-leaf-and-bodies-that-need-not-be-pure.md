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
   may store attributes, stand under a handler, take defaults, and come to an instruction it has no form for on one
   of its ways. Section 3.
4. **What that bought on the real programs is structure, not yet speed.** Of the executed bytecodes, 91 / 87 /
   85 / 86% are hir's own instructions (82 / 78.5 / 78 / 73% at docs/78), and the built-in tier's spliced bodies
   under hir fell from 1.6% of http_ping's bytecodes to 0.5%. Instructions per request moved by 1%:

   | one request | typed by hir, docs/78 | now | hir / built-in instructions, docs/78 | now |
   | --- | --- | --- | --- | --- |
   | http_ping | 82.0% | 91.1% | 0.968x | 0.954x |
   | marshal | 78.5% | 87.1% | 0.983x | 0.976x |
   | json_stream | 78.2% | 84.7% | ~0.97x | 0.93x (one run; this one moves 3%) |
   | sql_render | 73.1% | 86.1% | 1.001x | 0.991x |

   (`./python x/hirweights.py <program>`, `./python x/hirdiff.py <program>`, at ce84fba.) I expected more from item
   3 and say in section 3.4 why it is not there: the bodies that kept leaving were not rare paths, they are once a
   request, and where a body stops is where the cost of the call is.
5. **Two things I got wrong and one I nearly shipped**, all found by measuring or by tests that existed. Section 5.

## 1. Calls

`paal/hir/ir/ops.py` ("calls"), `lifting/calls.py`, `lowering/calls.py`. A call is made with the frame in order
and its window - callable, self or NULL, arguments - in the frame's slots, through hir's own call-out and landing
pads (docs/78 section 3):

| instruction | when | how |
| --- | --- | --- |
| `Call` | no plan; `CALL_KW` | the runtime's general call (`paal_call_py`, `paal_call_kw_py`), which takes the window over |
| `CallKnown` | the site settled on one function (`paal.sites.calls.KnownCall`) | the frame pushed through the code's runtime state (`paal_call_known`), or with defaults bound (`paal_call_known_defaults`) |
| `CallC` | a C callable (`CCall`) | the C function called directly, CPython's `CALL_BUILTIN_*` / `CALL_METHOD_DESCRIPTOR_*`; the window lent |
| `CallBuiltin` | `len`, `bool`, `weakref.ref(x)`, a weakref called, `object.__init__` | the one step in C; the window lent |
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
- **A body inside a body** stays as it was: pure, its way out the outer callee at the inner call - which composes,
  because the outer one can now say where that is.

### 3.3 Every bet has its check

A body that cannot go on once in a while is the splice working. One that cannot every time is a call made the
slow way, and nothing would say so - the caller no longer leaves, so the storm counter no longer moves. So:

- the cheap way out is checked **by rate**: every 64th at a call site the clock is read, and 64 within 2 ms tells
  the caller's code state what a storm of leaves at that CALL would have (`paal_hir_note_resume`);
- the dear way out is **counted as a leave is**: 64 at a call site, whenever.

Either way the engine's storm policy names the CALL and the code is made again with a `CallKnown` there
(`test_a_body_that_never_goes_on_stops_being_spliced`, `test_a_body_the_interpreter_keeps_finishing_...`).

### 3.4 What it did, and did not

On http_ping (`./python x/hirstorms.py http_ping`): 28 storms -> 21 with the first way out alone; 25 with stores
in bodies, whose dear way out storms where it is taken every request (three `if not self._prepared: self._prepared
= True; ...` methods - correctly given up). The built-in tier's spliced bodies under hir went from 265 to 75 of a
request's 16,665 bytecodes: hir splices most of them itself now.

Instructions per request did not move beyond noise from this item: 0.959x before it, 0.954-0.959x after. Why I
think that is, in order of confidence:

1. **The paths in question are not rare, they are once a request.** Every request makes new pipeline objects, and
   each lazy value's first use is one of those bodies' other path. With the call made after all that path costs a
   call - the same call the site cost after its storm had turned the splice off. The gain is the sites that stay
   spliced for their hot path; on this program the hot path of those sites runs two or three times a request.
2. **Where a body stops is where the cost is.** `check.not_none(self._x)` splices and always did. What does not is
   a body that calls something else, and that still ends the way there (in a body: no frame for the callee's
   callee). That is the lazy frame of docs/73 section 7 for a call-out *inside* a body - not built.
3. The property getters (7 of the remaining storms, 0.8% of the bytecodes) are still the built-in tier's splices:
   hir's own splice starts from a CALL, and a property read is a `LOAD_ATTR`.

So the honest reading: item 3 removed the reason bodies had to be pure and the cost of being wrong, and the
programs do not show it yet because what they need next is the call-out from inside a body.

## 4. What is left of the built-in tier in hir

The import list is unchanged: two seams, ten names (`paal/hir/tests/test_independence.py`). Through them, as a share
of the bytecodes one request executes (`./python x/hirweights.py`):

| | http_ping | marshal | json_stream | sql_render |
| --- | --- | --- | --- | --- |
| generic, no plan | 3.0% | 4.7% | 3.9% | 7.1% |
| operator fast paths (`specialized`) | 0.7% | 0.5% | 4.1% | 1.3% |
| the built-in tier's spliced bodies, getters, constructors | 1.5% | 1.2% | 0.4% | 0.5% |
| builtin calls not typed (`isinstance`, `type` in observed code) | 0.1% | 0.7% | 0.0% | 1.0% |
| the rest (`__call__`, `super`, polymorphic method reads) | 0.2% | 0.1% | 0.4% | 0.7% |

Statically, of what hir compiles of http_ping: 1,582 generic instructions of 13,381 (`./python x/hirgeneric.py
http_ping`; 3,855 of 13,909 at docs/77). By opcode: `LOAD_ATTR` 612 (no profile, or a method form with no plan),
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
- **Counting the dear way out by the clock.** With stores in bodies, a body whose way out after the store is taken
  every request never reached 64 in 2 ms, and stayed spliced at 1.5% of http_ping. Counted as a leave now.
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

VALIDATION

## 7. Timings

TIMINGS

## 8. Next

In the order of docs/77, as it stands:

1. **The call-out from inside a body**: the callee's frame made lazily around a call that is not spliced (docs/73
   section 7's "lazy frame-materialization point"), from the same `CalleeFrame` - the description exists, what is
   missing is making the frame, calling, and taking it down again without the interpreter. That is what lets a
   body that calls something stay a body, and by 3.4 it is where the programs' calls are.
2. **Property getters and constructors as hir's own splices** (the splice started from a `LOAD_ATTR`, from a class
   called): with 1, the built-in tier's spliced bodies are no longer asked for and seam 1 is planning only.
3. **Seam 2**: section 4's list, attribute reads first.
4. **The passes** (docs/73 M4). With calls, leaves and stores in the graph there is now something for guard and
   load elimination to work across: the `sum_totals` probe is the gate.

Not mine to start: the callee-made frame for calls that stay calls (docs/72 section 7, three questions), and
whether a resumed callee should have compiled entries of its own to go on at - which is the same question from the
other side.
