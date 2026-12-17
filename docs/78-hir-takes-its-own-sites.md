# 78 - hir takes its own sites: the storms that were hiding it, raises never made, and its own call-out

2026-11-18, the four hours you gave the order of docs/77 (planned sites as hir's own graph instructions, then its
own generic leaf, then inlining, then passes). This is step 1 for attributes, globals and cells, the first
instructions lowered through a call-out of hir's own, and one thing that was not on the list and mattered more than
anything that was: on the program closest to yours, hir was quietly giving a fifth of the work away.

Instruction counts are one request single-stepped on amd64 (`x/hirdiff.py`); the built-in tier's own count moves by
half a per cent between runs of the same tree, so a ratio is good to about that. Every number has its command.

## The short version

1. **On http_ping hir now compiles everything a request runs, and 82% of the bytecodes executed are instructions of
   its own graph** - from 56%, with 18.4% run by the built-in tier (`./python x/hirweights.py http_ping`, new).
   Its instructions per request are 0.97x of the built-in tier's with its own code, where they were 1.03x with a
   fifth of the code being that tier's. In time, on a quiet machine, hir is 0.77 / 0.67 / 0.74 / 0.79x of the
   interpreter on http_ping / marshal / json_stream / sql_render, against the built-in tier's 0.80 / 0.69 / 0.77 /
   0.81x: ahead on all four, by 2-4% (section 8a).
2. **The storms.** hir's only answers to code that kept leaving for the interpreter were the whole function
   compiled `observed`, then the whole function given to the built-in tier. http_ping had 46 such storms. Now a
   storm names its sites, as the built-in tier's does (docs/53): the instruction that kept leaving is lifted as
   itself, and the function stays. Section 1.
3. **Raises never made.** Your lazy-value idiom - `try: return self._lower` / `except AttributeError: pass` - and a
   cache cleared whether or not it was filled raised for real under hir: a message formatted, an exception and a
   traceback made, a frame object taken. hir's own answer is a *landing*: the absent case goes on past the
   handler's match with no exception. Section 2.
4. **hir's own call-out and landing pads.** An instruction that calls something which may run Python or raise was
   always the built-in tier's lowering. Attribute stores and deletes are the first that are not. Section 3.
5. **Read shapes**: every `LOAD_ATTR` the built-in tier had a cache for on these programs is typed by hir - class
   defaults, NamedTuple fields, class attributes, methods called off a class, the plain form with its PUSH_NULL -
   and closure cells, global values, the jumps on None. Section 4.
6. **The import list did not get shorter** (ten names, two seams, as docs/77 left it). What got smaller is what goes
   through them. Section 6 has the count and what is next.
7. **Three mistakes of mine found on the way**, two by tests that already existed and one by measuring. Section 7.

| one request | typed by hir, start | now | run by the built-in tier, start | now | hir / built-in instructions, start | now |
| --- | --- | --- | --- | --- | --- | --- |
| http_ping | 56.2% | 82.0% | 18.4% | 0.1% | 1.030x | 0.968x |
| marshal | 64.3% | 78.5% | 6.8% | 1.0% | 1.002x | 0.983x |
| json_stream | 71.9% | 78.2% | 0.0% | 0.0% | 0.99x | 0.97x |
| sql_render | 57.3% | 73.1% | 4.7% | 0.1% | 1.007x | 1.001x |

("Typed": of the bytecode instructions one request executes, those that are instructions of hir's graph and not
`Generic`. "Run by the built-in tier": in functions hir had handed over or refused. json_stream's count for the
built-in tier itself moves 3% between runs - 15.4M to 15.9M - so its ratio is looser than the others': the runs at
the last four commits gave 0.999x, 0.989x, 0.953x, 0.974x.)

The last column, commit by commit on http_ping, is the story of the block: 1.030x; the reads typed, 1.011x; hir
keeping its functions, 1.064x; raises never made, 1.011x; stores and deletes, 0.981x; cells and globals, 0.988x;
`isinstance` done wrong, 1.050x; done right, 0.974x; a module's names, 0.968x.

## 1. Storms: what was hiding hir

`x/hirweights.py` counts what one request executes, bytecode by bytecode, under the interpreter, and says what hir
made of each. The first run said 18.4% of http_ping was in functions hir did not have - not refused (four were),
but *given away*: compiled, stormed, compiled `observed`, stormed again, handed to the built-in tier. So docs/76's
"within a point of the built-in tier" was partly the built-in tier measured against itself.

`x/hirstorms.py` (new) says where each storm left from. Three kinds:

- **A typed read whose miss is the common case.** `HttpHeaders.lower`, `Completable.is_done`, six more: the lazy
  value. hir's `LoadField` leaves when the slot is empty; the built-in tier's cache falls through to the generic
  read in line, and elides the raise.
- **A plan of the built-in tier's that deopts every time**, under an instruction hir left generic: 16 spliced bodies
  and 7 spliced getters. The built-in tier storms at exactly these sites too (14 functions, the same offsets) and
  drops the plan; hir took the plans fresh at every compile and never learned.
- **The guard on the frame after a call** (10): a function an exception passes through has a frame object from
  then on. `observed` is the right answer to that one, and stays.

What changed (`paal/hir/runtime/engine.py`): the runtime already counts leaves by the instruction the interpreter
went on from. A compile's metadata now says which of those are frame guards and which are a typed instruction's or
a plan's (`frame_guards`, `site_leaves`). On a storm, an instruction that took a quarter of the leaves is lifted
as itself in the next compile (`Lifter(despecialize=...)`: a call so named is a call, a loop head so named carries
no number locals, the hoisting pass keeps out), the built-in planner is told to drop its plan there, and only a
frame guard's storm asks for `observed`. Four storms at most; one that names nothing new gives the function away,
as before.

http_ping: 46 storms -> 27. What the 27 name: plans of the built-in tier's under an instruction left generic (15
spliced bodies, 7 spliced getters, a few known calls) - which storm under that tier too - and 10 guards on the
frame. The four functions refused for `entry` (a function whose first statement is a loop) compile now: the graph
starts in a block of its own.

## 2. A raise that is never made

With hir keeping those functions, http_ping went from 1.011x to 1.064x of the built-in tier: the lazy reads now
raised under hir instead of being elided by the tier that used to get the function.

The built-in tier's elision is a plan its lowering consumes. hir's is in the graph. `LoadField` (and `DeleteField`)
take a `Landing`: where the slot is empty, the frame is put in order, its stack unwound to the handler's level,
the exception being handled before pushed as it stands and None in the place of the one never made, and the code
goes on in the block after the handler's match - a block entered from the frame, the way a handler's is
(`Dispatch.landings`). Nothing about it is special-cased downstream: the handler's own `POP_TOP` and `POP_EXCEPT`
run as lifted, on what they would have found.

The handler must be `except AttributeError:` with no name bound, and nothing between its match and its
`POP_EXCEPT` that could see the exception - locals and constants loaded, the stack shuffled: `pass`, `return x`,
`return None` (`paal.sites.handlers.handler_cannot_see`, shared; wider than the built-in tier's shape, which wants
`POP_EXCEPT` first). A guard at the read holds the handler's `AttributeError` to the builtin, so only in code
compiled for its dicts. Not inside a body spliced in.

Back to 1.011x; with the deletes of section 3, 0.981x.

## 3. hir's own call-out, and its own landing pads

Until now "an instruction that may run Python, or raise" meant `Generic`: the built-in tier's lowering. The
engine's own, in two halves:

- **Lowering** (`lowering/rules.py`, `Emitter`): `call_out(instr, state)` puts the frame in order with hir's code -
  the stack in its slots, the stack pointer, the instruction; `raised(instr, state)` is where an error goes: the
  frame's exit, or a landing pad of hir's own that puts the frame into the traceback, takes the exception, unwinds
  to the instruction's handler and enters it (a block of the graph). `consumed` says what the instruction took.
- **Lifting** (`lifting/rules.py`, `Lifting`): `call_out()` before - pending locals given their objects, the stack
  made objects; `ran_python(then)` after - the wager on the frame, or `observed`'s forgetting.

First users: `StoreField` (the runtime's locked store; a miss of its guards leaves with nothing stored),
`DeleteField` (the interpreter's delete behind the plan's guards; an absent value lands, or raises into hir's pad)
and `IsInstance` (below). The same calls are what a typed call of a C function or a known function needs, and
what a generic leaf made from `paal/opinfo` needs: that is why they came before those.

One thing every such instruction has to get right, which the test helper's `observed` compile holds it to: in a
function compiled `observed`, what follows an instruction that may run Python reads the whole operand stack back
from the frame. So such an instruction must leave the stack there on every way through it - or not be used in
that mode. `IsInstance`, whose answer is a flag and whose common way stores nothing, is not.

## 4. What is typed now

`lifting/attributes.py`, planned by `profiles/plans.py` from `paal.sites` and the runtime's own plans:

| the read | what it is in the graph |
| --- | --- |
| an instance value behind a class default (a dataclass field's) | type guard, `LoadField` with the default for an empty slot |
| ... behind a default whose type could change | and a guard on that type's version |
| a NamedTuple's field | type guard, `LoadTupleItem` |
| a callable kept in an attribute, called | `LoadField`, and nothing for its self |
| a method read in the plain form with its `PUSH_NULL` | as the method form: the function, the instance |
| a class's own attribute (`Color.RED`) | identity and `GuardClassVersion`, the value a constant |
| a method called off the class (classmethod, staticmethod, function) | the same guards, the function a constant |
| a class's constant through an instance (`self.LIMIT`) | type guard, no instance has the name, a constant |

Also:

- `LOAD_DEREF`: the cell, then its value as an instance value is read.
- `LOAD_GLOBAL` of a name that is not a definition, in code compiled for its dicts: `ReadGlobal`, the value from
  the name's watched cell, the cell refilled in line when a rebinding emptied it.
- `POP_JUMP_IF_NONE` / `_NOT_NONE` of a value the stack owns: given up on the edge where it is something.
- `type(x)` (`TypeOf`: a load) and `isinstance(x, C)` (`IsInstance`), where the builtin is a constant on the
  stack - which a global read of a definition leaves. `isinstance` answers in line for the exact type, then asks
  what the runtime remembers without running anything (`paal_isinstance_remembered`: a base, a tuple of classes,
  a plain class the type is no kind of, an ABC's remembered answer), and only then makes the full check, with the
  frame in order on a path of its own. Its flag goes straight into the jump after it.
- A name read off a module that is itself a constant - `check.state`, `os.path.join`: read as a global of the
  module's dict is. A definition is a guard on the name's cell and the object as a constant, so a function called
  off a module is one a call can splice; anything else is its value from the cell.
- **A generator's code, and a coroutine's**: watched globals were withheld from code that is resumed, on the
  ground that its frames come back in past the entry's check of the dicts. They come back in *through* it: every
  resumption enters at `Dispatch`. The check is now made there each time (a frame of other dicts is the
  interpreter's as it stands), and everything above holds in generators - definitions as constants, global
  values from their cells, landings. This is the part of the block that bears on async code.

What these bought in instructions is small - a typed read replaces a cache of the same guards - until something
uses the fact that they are in the graph: one type guard now serves every read and store of `self` between two
calls, where each of the built-in tier's caches checks again. http_ping: 1.030x -> 1.011x from the reads alone.

## 5. Structure

The lifter was 1,911 lines and the lowering one `if` chain. New families do not go into either:

- `lifting/tracking.py`: the lifter's stack entries, state, spliced-body record - public. `lifting/rules.py`:
  `Lifting`, what a rule family works through. `lifting/attributes.py` and `lifting/calls.py`: the first two
  families.
- `lowering/rules.py`: a rule per instruction class (`@lowers(StoreField)`), `Emitter`.
  `lowering/attributes.py`, `lowering/calls.py`.
- An op declares `ARG_REPS`, `LEAVES` and `MEETS` on its class; the verifier and the lowering read them (the older
  ops are still in their tables).
- `paal.sites.attributes`: `class_member` and `instance_method` hoisted out of the planner's site loop, so that an
  engine can ask per site; `paal.sites.handlers.handler_cannot_see`.

## 6. What is left of the built-in tier in hir

The imports are as docs/77 left them. What goes through them, as a share of the bytecodes one http_ping request
executes: 40% at the start of the block (15% under one of that tier's plans, 7% bare, 18% in functions given
away), 15% now:

| | http_ping | marshal | json_stream | sql_render |
| --- | --- | --- | --- | --- |
| generic, bare | 6.2% | 11.0% | 6.8% | 14.0% |
| known calls | 2.0% | 1.2% | 1.1% | 3.1% |
| C calls | 1.3% | 1.0% | 2.4% | 2.8% |
| the built-in tier's spliced bodies and getters | 2.5% | 1.2% | 0.1% | 0.1% |
| builtin calls (`len`, weakrefs; `type` and `isinstance` where not typed) | 1.5% | 0.8% | 0.1% | 1.1% |
| operator fast paths | 0.7% | 0.5% | 4.1% | 1.3% |
| the rest (`__call__`, record constructors, getters called, `super`) | 0.4% | 0.1% | 0.8% | 1.1% |

(`./python x/hirweights.py <program>` at 0f9a950.)

Next, in the order of docs/77 and by these weights:

1. **Calls as hir's own instructions** - a C function, a known function, `len` - through the call-out of
   section 3. With that, nothing under a plan of the built-in tier's is left but its spliced bodies.
2. **The generic leaf from `paal/opinfo`**: the bare 6-14%. `GET_ITER`, `CONTAINS_OP`, `BUILD_*`,
   `UNPACK_SEQUENCE`, the untyped operators: each a helper call over values through the same call-out. Then
   `_Host` goes.
3. **Inlining as docs/73 section 7 has it.** The storms say where it pays first: 15 of http_ping's 27 are the
   built-in tier's spliced bodies whose cold path is taken - the first use of a lazy value. Re-running the whole
   call in the interpreter is what a purity rule buys; resuming in the callee where it left is what keeps them
   inline.

## 7. Three mistakes of mine

- **`isinstance`, committed unmeasured.** The first version called `PyObject_IsInstance` for everything past the
  exact type. sql_render went to 1.144x of the built-in tier, http_ping to 1.050x: an ABC was asked through
  `ABCMeta.__instancecheck__` in Python, and every "no" looked the object's `__class__` up - both of which that
  tier's plan avoids, with helpers the runtime already had. The machine was busy with a soak and I committed
  without the four `x/hirdiff.py` runs; the validation round that started on that commit was thrown away. The
  runs take four minutes.
- **A cache keyed by `id()` of a temporary.** `paired_null` kept each decoded code's instruction sites under
  `id(decoded)`; a spliced body's decoded code is freed and its id reused. `test_cross_arch[game]` failed on it
  twice under load, with a `KeyError`; a wrong block was as possible. Held with the code now.
- **A name not imported.** A `NameError` in the lifter is an engine error: the function goes to the built-in tier
  and nothing fails but a test that asks who compiled it. mypy catches it and the commit gate held; it cost
  ten minutes of wondering why a closure was `optimized`.

And one in the tests: two of the new ones looked at the graph of a function other cases had been through in the
same process; under another test order (emulated arm64, six workers) those cases' forced leaves had become a storm
and the site was given up. They run code of their own now.

## 8. What was run

Each on a detached copy of the commit named. In the small first: every family went in with tests through
`paal/hir/testing.check` (the interpreter's outcome against the compiled one, each way out forced, each side path
forced, the `observed` compile) - `test_attributes.py`, `test_stores.py`, `test_storms.py`,
`test_builtin_calls.py`, and additions to five more: 237 tests in `paal/hir/tests` now.

| commit | what | result |
| --- | --- | --- |
| 413b7c0 (stores, deletes, cells, globals) | whole tree, `pytest paal -n 40` | 3453 passed |
| | suite under hir; with no hook | 426 passed; 405 passed |
| | full soak, hir | 110 modules, 0 differing |
| | full soak, built-in tier | 110 modules, 0 differing |
| | quick soak, hir with no hook | 24 modules, 0 differing |
| | hir tests on emulated arm64 | 223 passed, 2 failed: the two order-dependent tests of section 7 |
| c47e5f8 (generators' globals, `type`, `isinstance`) | whole tree | 3460 passed |
| | suite under hir; with no hook | 426 passed; 404 passed, 1 failed - the virtual-timer test (docs/74) |
| | full soak, hir | 110 modules, 0 differing |
| | quick soak, hir with no hook | 24 modules, 0 differing |
| 78a02b3 | the changed families on emulated arm64 (72 tests) | 72 passed |
| 9b520c8 (the last change to the lifter) | whole tree | 3461 passed |
| | suite under hir | 426 passed |
| | quick soaks, hir and built-in tier | 24 modules each, 0 differing |
| 0f9a950 (a module's names: the last code commit) | whole tree | 3463 passed |
| | suite under hir | 424 passed, 2 failed: the virtual timer and the docs/42 flake; that file alone, 4 passed |
| | quick soaks, hir and hir with no hook | 24 modules each, 0 differing |
| | thorough soak (`--full` settings) of twenty modules under hir | 20 modules, 0 differing |
| | attribute, fused-read and body-global tests on emulated arm64 | 43 passed |

(110 modules: the full set less `test.test_dynamic`, docs/77.) Along the way, at each of the four commits before:
whole tree, suite under hir and a quick hir soak, on a copy. Their failures were the `id()` bug of section 7
(`test_cross_arch[game]`); three built-in-tier tests that had only ever seen that tier's metadata because hir gave
their functions away (listed as skipped under `--engine hir`, their substance now in hir's own tests); and three
tests that fail now and then under load on any tree - the virtual timer, `test_compile_workers` (it counts worker
processes machine-wide, and my measurements start some), and the open flake of docs/42
(`test_deopt_inside_a_handler_reraises_in_the_interpreter`), whose captured reason this time was `instrumented`.

(The twenty: generators, coroutines, asyncgen, contextlib, itertools, functools, collections, dataclasses, enum,
typing, json, argparse, re, descr, class, datetime, decimal, statistics, pickle, copy. The full 110 under hir were
last run two code commits earlier, at c47e5f8.)

Not run: macOS; the `glue`, `glue2`, `game` and `numeric` suites' timings.

## 8a. Timings

`./python x/hirbench.py real` at 0f9a950, machine otherwise idle; one call, the least of several rounds, in ms,
with the ratio to the PGO+LTO interpreter:

| | interpreter | built-in tier | hir | hir, no hook |
| --- | --- | --- | --- | --- |
| http_ping | 9.33 | 7.45 (0.80x) | 7.21 (0.77x) | 8.15 (0.87x) |
| marshal | 4.84 | 3.32 (0.69x) | 3.25 (0.67x) | 3.62 (0.75x) |
| json_stream | 6.28 | 4.81 (0.77x) | 4.62 (0.74x) | 5.04 (0.80x) |
| sql_render | 5.16 | 4.20 (0.81x) | 4.09 (0.79x) | 4.20 (0.81x) |

This morning's (docs/76, at 16a0f89), same columns: 9.26 / 7.49 / 7.55 / 8.57; 4.78 / 3.38 / 3.45 / 3.64; 6.16 /
4.87 / 4.88 / 5.26; 5.13 / 4.23 / 4.15 / 4.26.

hir is ahead of the built-in tier on all four, by 3.2%, 2.1%, 4.0% and 2.5% of that tier's time in the same run,
and ahead of this morning's hir by 4.5%, 5.8%, 5.2% and 1.3%. The interpreter's own column moved 1-3% between two
runs today (a run one commit earlier, at 9b520c8, had it at 9.28 / 4.74 / 6.09 / 5.07, the built-in tier at 0.81 /
0.71 / 0.79 / 0.82x and hir at 0.78 / 0.69 / 0.76 / 0.84x - sql_render then still behind): a point of a ratio is
noise, and a difference between two engines is best read within one run.

The asyncio workload (`./python x/asyncbench.py`): interpreter 1.227 ms, built-in tier 1.204 ms (0.98x), hir 1.185
ms (0.97x), hir with no hook 1.322 ms (1.08x). This morning: 1.180, 1.184, 1.226, 1.316. The interpreter's own
figure moved 4% between the two, so the most this says is that hir no longer trails there (1.226 -> 1.185 ms); it
does not say anything wins. docs/76's reading of that workload stands: the cost is in calls and resumptions that
stay calls.

## 9. Tools

| | |
| --- | --- |
| `./python x/hirweights.py <program> [top]` | one request's bytecodes, by what hir made of each; the generic ones by opcode and plan; what hir does not compile, by function and why |
| `./python x/hirstorms.py <program>` | each storm: the instruction left at, what leaves there, the plan under it |
| `./python x/hirgraph.py <program> <qualname>` | the graph of one function of a real program as the engine compiled it, with its source |
