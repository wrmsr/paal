# 83 - hir imports nothing of the built-in tier's

2026-11-19, after docs/82, on your reply to it: "finish the final decoupling of hir and baseline, I don't want hir
to import baseline at all or anything out of it. Even if performance suffers even more, just get it decoupled and
working and get back to me ... don't start that [the performance loss] automatically."

Times are `x/hirvary.py --jobs 6 --repeat 6` on the idle container (medians of six processes a side, six at a
time; compare along a row).

## The short version

1. **Done.** No module of `paal/hir` imports `paal.baseline`, and nothing hir imports reaches it. The last name -
   the built-in lowering class, subclassed as scaffolding - is gone; what it gave is hir's own code (section 1).
2. **A test holds it there** (section 3): direct imports, and everything reached through what hir imports. One
   module is not followed, `paal/runtime.py`, and a third test holds that it is the only module between the two.
3. **Nothing was lost by this step** (section 5): against the commit before it, marshal 1.004x, json_stream
   0.998x, sql_render 0.997x, and http_ping 1.011x, 1.008x and 0.992x in three runs - no difference the method
   resolves. A stepped request executes the same generated code: json_stream's count is equal to the instruction,
   the others' within 0.2%. The cost of the decoupling stays what docs/82 measured: 5 to 8% on three programs, 22%
   on json_stream.
4. **It works** (section 6): the whole tree (3,542 passed), hir's tests with direct entries and under reference
   counting, the built-in tier's suite under hir with and without the hook, emulated arm64, and four soaks -
   hir, hir with no hook and the built-in tier in full (110 modules each), direct entries quick - with nothing
   differing. Two shape tests failed in the reference-counting run under load, as they have before, and pass alone.
5. **Not started, as you said:** winning that time back (section 7 has the list as it stands). And one thing
   that is yours to rule on, because it is outside `paal/hir`: a hir *session* still runs the built-in tier
   (section 4) - its first tier compiles every function first and records the profile hir compiles from, and
   what hir does not take goes to it.

## 1. The last name, and what is hir's own in its place

After docs/82 `paal/hir/lowering/mirlowering.py` still had `from ...baseline.lowering import _Lowering` and a
`class _Host(_Lowering)`: no instruction was lowered by it any more, but the lowering was built on an object of
it - its builder, its two parameters, its counter of labels - and called some fifteen of its methods. Each is now
written in hir, in hir's terms:

| what | where it is now |
| --- | --- |
| the function being made: the builder, the `frame` and `tstate` parameters, the frame's localsplus, labels, the bytecode notes and header in the asm | `Lowerer.__init__`, `Lowerer.lower` |
| a slot's address, the frame's stack pointer, a constant pinned by address (declared immortal where it is) | `Lowerer._slot`, `_set_sp`, `_pinned` |
| True or False from a flag, by arithmetic | `Lowerer._bool_ref` |
| float `+ - * / **` on two doubles: a zero divisor and a NaN from the power miss, to the interpreter | `Lowerer._float_binary` |
| the frame handed to the interpreter at an instruction | `Lowerer._hand_over` |
| the frame entered in the traceback | `Lowerer._traceback_here` |
| the breaker word's version at entry; the word a SEND comes back through | `Lowerer.lower` |
| RAISE_VARARGS, RERAISE, YIELD_VALUE, SEND - the ends of a block that are instructions on the frame | `paal/hir/lowering/ends.py`, over the `Emitter` interface like every other rule |
| the landing pad of a RERAISE whose handler is given the faulting instruction | `_Pad.restored`, `Emitter.raised(..., restored=)`, `Lowerer._emit_pad` |
| the tags of a yielded value | `paal/cpy/conventions.py` (`YIELD_TAG`, `YIELD_FROM_TAG`): shared, as the error labels are |

The one piece with any thought in it is the last but one. hir had landing pads of its own already, for its own
instructions; the built-in object emitted a second set, for the terminators it lowered - and only that set had
docs/70's fix: a `RERAISE 1` puts the frame's instruction pointer back to the instruction that first raised, and a
handler around it that is given `lasti` must be given *that*, read back from the frame, not the RERAISE's own
place. There is now one set of pads, with the fix in it. Disabling it makes five of the new tests fail (below).

hir's lowering is 4,127 lines in nine modules (`wc -l paal/hir/lowering/*.py`); the file of the class it stood on
is 6,016 (`wc -l paal/baseline/lowering.py`).

## 2. What went with it

Things that existed only to feed that object, or only for the built-in tier's plans, which hir stopped taking in
docs/82. All dead code by now; none of it changed what is generated:

- The scratch its plans ran in (a word for builtin paths, a C call's argument vector, a frame per spliced body)
  and its own list of pads, in `lower()`.
- `SitePlans.global_cells` and `.global_forms`, their computing in `plan_sites`, their passing through
  `generate` and `Lowerer`, `'global_cells'` in the compiled metadata. A global hir reads is a guard of hir's on
  cells of hir's (`body_cells`); nothing read the planner's.
- In the lifter: the fused read (`fused=`, `Graph.fused`, `_fuse`, `more_out`), the set of instructions kept for
  a built-in fast path (`planned=`), `CallPlans.others` and `.plain`. Every CALL no plan covers is a plain call
  of the graph's, with no flag to say so (`PLAIN_CALLS` was `NO_CALL_PLANS` with the flag).
- Comments that described hir's instructions as "what the baseline lowers".

`x/hirgeneric.py` printed which generic instructions had a plan of the built-in tier's under them. It had been
failing since hir began to plan for itself (docs/82) - I had not run it since. It is the plain census by opcode
now.

## 3. The test that holds it

`paal/hir/tests/test_independence.py` held a list of the names still imported, which could only shrink: ten, five,
one. It now holds three things:

1. No module of `paal/hir` - tests and their helper included - imports `paal.baseline`.
2. Nothing the engine imports reaches `paal.baseline`, however far in (the shared packages are shared, not a way
   round). If something does, the failure names the chain: `paal.baseline.x <- paal.sites.y <- paal.hir.z`.
3. One module is not followed in (2): `paal/runtime.py`. The third test holds that of everything hir reaches it is
   the *only* one that imports the built-in tier, so a second cannot appear behind it unnoticed.

(2) covers the engine and its test helper, not its tests: those use `paal.tools` (the timing and soak tools),
which run every engine.

## 4. What a hir session still runs of the built-in tier's

This is not an import of hir's, and I have not touched it - it is the shape of a session, and a design question
rather than a cleanup. It is here so that "decoupled" is not read as more than it is. All of it is in
`paal/runtime.py`:

- **The first tier.** Every function is first compiled by the built-in first tier (`BaselineCompiler`), which
  records the profile (`paal.feedback`, shared) that hir compiles from. hir's engine asks the runtime for it
  (`runtime.compile_builtin`) when a function has no profile yet.
- **What hir does not take.** A function hir refuses, or gives up on after storms, goes to the built-in
  optimizing tier (`runtime.compile_builtin` again; `OptoCompiler`).
- **Which dicts a code object runs with.** The runtime keeps that with four functions that live in
  `paal/baseline/inline.py` (`code_dicts`, `dicts_by_address`, `note_function_dicts`, `note_other_dicts`); hir is
  handed the answer (`runtime.globals_of`). This one is just in the wrong package: it is the session's, and moving
  it to a shared one is an hour with its tests.

So `paal/baseline` cannot be deleted yet, though hir no longer knows it exists. What it would take is your call:
a first tier that is not the built-in one (hir's own profiling code, or the interpreter's own specialization as
the profile, or `paal/rote`), and an answer for a refused function (the first tier's code, or the interpreter).
I have not started on either.

## 5. Time

`./python x/hirvary.py http_ping,marshal,json_stream,sql_render --jobs 6 --repeat 6 "before=@W;" after=`, with
`W` a worktree of `38e7bde` (docs/82's last commit) and the tree at `c7f69b4`; ms a call, medians of six
processes a side:

| | before | after | |
| --- | --- | --- | --- |
| http_ping | 7.162 | 7.239 | 1.011x |
| marshal | 3.543 | 3.556 | 1.004x |
| json_stream | 5.581 | 5.570 | 0.998x |
| sql_render | 4.274 | 4.263 | 0.997x |

http_ping's 1.1% is the size of thing six processes do not settle (docs/81: what got compiled when moves a
process by up to 2.7%), so it was run again: 7.132 against 7.190, 1.008x, with two of the six "after" processes
4% *faster* than any "before"; and a third time with `--repeat 12`: 7.254 against 7.197, **0.992x**. There is no
difference there to find.

Nor should there be one. The same command with `--foot --jobs 4 --repeat 1` steps one request on each side
(one process a side, so each row has the variation of what that process happened to have compiled):

| | generated-code instructions, before | after | lines of generated code, before | after |
| --- | --- | --- | --- | --- |
| http_ping | 192,594 | 192,188 | 7,683 | 7,666 |
| marshal | 99,444 | 99,497 | 1,384 | 1,388 |
| json_stream | 3,160,152 | 3,160,152 | 2,680 | 2,682 |
| sql_render | 229,385 | 229,866 | 2,616 | 2,627 |

What changed in the code generated is out of line: the pads of the four terminators are hir's kind now (the
slots above the handler given up by one call, where the built-in pad did it in line), and one pad serves
every instruction whose handler does not ask where the fault was.

So hir stands where docs/82 left it against the lowering it used to embed: +6.9% http_ping, +8.3% marshal, +5.4%
sql_render, +21.6% json_stream. That is the loss the next block is for.

## 6. What was run

From a detached snapshot of the commit that removed the import (`5f0d37c`), 22:30 to 23:20 UTC:

| what | result |
| --- | --- |
| the whole tree, `pytest paal -n 40` | 3,542 passed, 169 skipped, 8 xfailed |
| hir's tests, `--direct-entries` | 318 passed |
| hir's tests, `--hir-refs 8` | 316 passed, 2 failed - see below |
| the built-in tier's suite, `--engine hir` | 424 passed, 237 skipped |
| the same, `--engine hir --hookless` | 403 passed, 258 skipped |
| emulated arm64 (`x/a64/run.sh`): generators, generic, basics, frames, loops, calls, globals, stores | 108 passed |
| `paal.tools.soak --engine hir --full` | 110 modules, 0 differing (2 known) |
| `paal.tools.soak --engine hir --hookless --full` | 110 modules, 0 differing (1 known) |
| `paal.tools.soak --full` (the built-in tier: `paal/cpy/conventions.py` is shared) | 110 modules, 0 differing (2 known) |
| `paal.tools.soak --engine hir --direct-entries` | 24 modules, 0 differing (1 known) |
| afterwards, at `c7f69b4`: the new `test_ends.py` and `test_independence.py`, plain / `--direct-entries` / `--hir-refs 8` | 22 passed, each (`test_ends.py`); 3 passed |
| the same two files on emulated arm64 | 25 passed |

The two failures under `--hir-refs 8` are `test_generators.py::test_a_number_stays_one_between_yields` and
`test_stores.py::test_the_instruction_is_the_engines_own[clear]`: assertions about a graph's shape, on a function
that was compiled `observed` because that run shared the machine with three other suites and the emulator. The
first was on DEVELOPING.md's list of tests that fail now and then and the second is now; both failed in
validations before this step (`[clear]` at `c3eb745`; the generator one twice during docs/82). On the idle machine afterwards:
five runs of the two alone and one of their two files whole, all `--hir-refs 8`, all passed. I did not fix them -
they are not this step's - but they have now cost four validation rounds a second look, and making them wait for
a complete profile is a small job I would do first in the next block if you agree.

New: `paal/hir/tests/test_ends.py`, 22 tests, for the code that is hir's own since this step - held to the
interpreter on every way out (`hir.testing.check`: guards broken, each leave forced, observed):

- the forms of `raise`: an instance, a class, anything at all, `from` a cause, `from None`, a cause that is no
  exception, the bare one;
- an exception raised again out of a `with`, a `finally`, a named `except`, nested: what is compared includes
  each traceback entry's line and the line each finished frame is left at, which only the pads and the frame's
  instruction pointer decide;
- `yield from` a generator and an iterable: values sent, exceptions thrown in, closed part-way;
- float division and power where float's own slot does more than the machine instruction (a zero divisor of
  either sign, a negative base to a fraction, overflow).

With the pad's restored fault disabled, five fail (`chained`, `nested_with`, `named_except_in_with`, `after_with`,
`in_named_except`): the tests see what they are for.

## 7. What is next, and not started

Unchanged from docs/82, section 3 - the fast paths the built-in tier had at instructions hir still leaves as they
are, to come back as instructions of hir's graph, by what `x/hirweights.py` and `x/hirlines.py` say they cost:
subscripts and truth tests by type, calls of classes, `super().name`, method reads off more than one type. Then
your list after docs/81: guards asked twice, reference-count traffic. json_stream first - it is the one program
where hir is behind the built-in tier.

Still waiting for you, from before: docs/81 section 9 (`*args/**kwargs` wrappers spliced); and now section 4
above.

## 8. What I got wrong

- `x/hirgeneric.py` was left failing for a day (section 2): a tool in `x/` that reads another module's fields
  breaks silently when they go. I now grep `x/` for a name before removing it.
- The first cut of the independence test left six modules unfollowed, from a list I had made by reading. Only one
  needed it. I found that by trying the narrower set, not by reasoning - the test is the stronger for it.
- I said the generated code would not change at all and then measured 1.1% on http_ping. It took three runs to
  say that it was nothing; the stepped footprint, which does not depend on timing, said so in one. For "did this
  change the code?" the footprint is the first thing to run, not the last.

## 9. Afterwards: the registry moved, and what the first tier's profile is

Your reply: move the registry "off the bat", and - how does the built-in tier power hir through profiles, what
exactly does it collect, and is that a coupling already?

**The registry** is `paal/codedicts.py` (`2d1ed71`): moved whole and unchanged out of `paal/baseline/inline.py`.
`paal/runtime.py` now takes two things of the built-in tier's - `BaselineCompiler` and `OptoCompiler` - and
`test_independence.py` holds it to exactly those. Run on a snapshot of that commit: the whole tree, 3,564 passed and 2 failed - the two shape tests of
`test_stores.py` on DEVELOPING.md's now-and-then list (`[clear]` and its neighbour), which passed five runs of
five of their file alone afterwards; quick soaks of the built-in tier and of hir, 24 modules each, nothing
differing.

**What the first tier records** (so that the answer is in the log, not only in a conversation). Every function is
compiled first by the built-in first tier, whose code writes into a buffer of its own as it runs
(`paal/feedback.py`: one 64-bit word per observed operand, a state machine: never seen -> one type -> several):

- for fourteen opcodes, the type of each operand: `BINARY_OP` (which is also subscript reads on this CPython),
  `COMPARE_OP`, `UNARY_NEGATIVE`, `UNARY_INVERT`, `UNARY_NOT`, `TO_BOOL`, `IS_OP`, `CONTAINS_OP`, `STORE_ATTR`,
  `DELETE_ATTR`, `LOAD_SUPER_ATTR`, `STORE_SUBSCR`, `GET_ITER`, and `LOAD_ATTR` - which has two words: up to two
  receiver types, or "the receiver was this one class, itself";
- for `CALL` and `CALL_KW`, one word for what was called: a function's code object (marked if through a bound
  method), a builtin by its method definition, a class, or the type of an instance that was called.

hir asks three questions of it (`paal/hir/profiles/sites.py`: `operand_types`, `receiver`, `called_instance`), its
planner reads the call words (`runtime.compiling.plan_sites` over `paal/sites`), and a body spliced in is lifted
from its callee's buffer. Everything else hir knows it gets for itself: the live objects at compile time (a
type's layout and version, a global's value behind a watcher), where its own code leaves (`_rt`'s count per
instruction), and how often a spliced site ran (its own counting code, docs/81).

**Where the coupling is.** The format, the readout and the list of opcodes are shared (`paal/feedback.py`). The
layout of a buffer is `_plan_feedback` in `paal/baseline/codegen.py` and the code that writes the words is
`_emit_feedback*` in `paal/baseline/lowering.py`, some 180 lines inside the first tier's lowering. So anything new
that has to be seen *before* hir's first compile is a change to the built-in tier, whose optimizing tier reads the
same buffer. And apart from who owns the code, the profile has limits of its shape: it stops when hir's code
takes over (a guard that keeps failing is given up, never re-learned); one type or "several", with no counts - no
branch weights, no "nine in ten"; one buffer per code object, so a helper called with ints here and strs there is
"several" in both places.

It is not what limits the next block: subscripts, truth tests, class calls, `super()` and two-type method reads are
all in the profile already. The first thing that will want more is layout by how often a branch is taken (docs/81:
lines and taken branches are the cost), which needs counts.

