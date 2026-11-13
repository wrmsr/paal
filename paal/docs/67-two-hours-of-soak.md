# 67. Two hours of soak

*2026-11-13. The merged tree - the rote engine (docs/66) with pyqbe's runtime and memory work (docs/65) - soaked for
two hours on every core, and one test flake run down. The new code came through: nothing found is the rote
engine's or the merge's. Three things were found that were there before, two of them in the shared runtime; each
has a test in the tree now.*

## What ran

| | result |
|---|---|
| `python -m paal.tools.soak --engine rote --full` | 109 modules, 0 differing (1 known), 40.9 min |
| `python -m paal.tools.soak --full` (the built-in engine) | 109 modules, 2 differing: `test_json` (a crash), `test_exceptions` (two tests) - both below |
| `PAAL_FUZZ_SEEDS=120 pytest paal/tests/test_fuzz_glue.py --engine rote` | 240 passed; 6 gave up waiting for a compile on a machine with every core taken twice over, and passed rerun |
| engine switches under threads: 60 sessions, alternately rote and built-in, twelve threads calling without pause | no wrong result, no crash, every session ended with its own engine's code |
| the JIT suite, `pytest paal --skip-backends`, three runs at a time, twelve runs in all | see "What a busy machine does to the tests" |
| the JIT suite once more, with the tests as they now are | 1020 passed, 2 xfailed |

(The engine-switch run was a scratch script; the rest are the commands shown.)

## The refcount flake

`test_optimized_code_keeps_refcounts_balanced` had failed once: a function's reference count three higher after a
measured run than before it. `test_super_keeps_refcounts` failed the same way during the soak, by two.

It is no leak in generated code. The test's own comment had the cause - a compile that lands inside the measured
window pins the objects its plan names, and the code it replaces keeps its pins too (docs/49) - and what was
missing was why a compile would land there after all the waiting the test does:

- **The workloads storm first.** Their attribute values are big ints, and the optimizing tier's int sites are
  specialized for small ones: each such site deopts on every call until its sixty-fourth, which asks for a
  recompile that despecializes it (docs/53) - one site per recompile. `attr_sum` and `method_sum` have two such
  sites each and `Order.total` one: five recompiles, one after another, before the code is what it will stay,
  with every call in between a deopt. On a quiet machine that is over within the test's 200 warm-up calls. On a
  busy one each recompile lands seconds later, and the last of them lands in a measurement window.
- **The test judged that window anyway.** It tried four windows, took the first with no compile in it, and after
  the fourth took what it had.

The same test with every window judged: 1,872 windows over 312 processes, on a machine loaded up to a hundred and
forty runnable processes for its 48 cores. 198 windows drifted, and in every one the workload itself had been
recompiled during the window; no window without such a recompile drifted at all. Where the drift was also traced
to who newly referred to the object - the first batch and the last, 50 windows - the new references were all
there to be found, in the new compile's metadata. (Scratch scripts: there is no command in the tree for this.
What is in the tree is the fix.)

`paal.testing.settle_jit(run, fns)` runs a batch of the workload until a whole batch causes no compile and no
deopt - the storms over, however long each recompile took to land. The two tests settle first; the first judges
a window by what is attached to its functions before and after (a compile already under way when the window
opened is in no count of requests), tries six, and says what was compiled in them if it fails. About two dozen
other tests take reference counts around a run in ways of their own; none failed, and any that does is the same
question first.

## A deep generator chain, resumed after its code was compiled

`test_json` under the built-in engine died of a segmentation fault in one full-soak run, and of CPython's own
`Unrecoverable stack overflow` abort in another - three times in nineteen runs of the module, one of them on
origin/master as it was before any of the rote work. pyqbe's write-up (docs/65) had met it once and left it open.

`test_highly_nested_objects_encoding` encodes 200,000 nested dicts under a recursion limit of 5,000 and expects a
RecursionError. The pure-Python encoder is a chain of generators, one per level, each suspended in `yield from`
the next; every chunk the consumer asks for re-enters the whole chain on the C stack, level by level. Under an
eval-frame hook a level costs C stack - under the interpreter some 760 bytes, and under native code that plus the
function's own frame, which for the encoder's functions is 2.1 to 2.8 KB. So:

1. the chain is built while the encoder's functions are still the interpreter's - thousands of levels fit;
2. their native code lands (the soak compiles everything that runs);
3. the next chunk re-enters the chain with native frames, and runs out of stack part of the way down;
4. the frame that could not be entered is cleared - as ceval clears a frame it cannot enter - and that drops the
   rest of the chain, which CPython closes generator by generator in `gen_close` / `gen_close_iter`: a level of
   C recursion per generator, with no check, starting from the bottom of the stack.

Whether a compile lands mid-chain is timing, which is why it was one run in six. `paal/tests/
test_generator_chain_resume.py` does it on purpose - 5,000 levels built with nothing compiled, the three functions
compiled on request, one more chunk asked for - and dies every time: under the built-in engine at the tree before
both lines of work (bd1ecf2), on origin/master, on this tree, and under rote. It is marked as an expected failure.

It takes a recursion limit raised past the default: at 1,000 levels a chain fits an 8 MB stack either way. (A
thread with a half-megabyte stack is another matter, and was not tried.) What to do about it is not obvious and
was not attempted: the failure is discovered with no stack left to clean up in. The asymmetry is the root - a
frame the interpreter started becoming more expensive to resume - and a generator that stays with whichever of
the two started it would not have it.

## The line a finished frame reports

`test_exceptions`' `test_lineno_after_with` and `test_lineno_in_named_except` differed in the built-in engine's
full soak. They read `f_lineno` off a traceback's frames after the call is over. The interpreter leaves a frame
at the cleanup instruction the exception went out through; compiled code leaves it at the instruction that
raised - a line early - or at one with no line (`None`). The traceback's own line numbers are right.

It is the shared lowering's: both engines, both tiers, origin/master too. It had not shown in a soak because the
two functions are called once a round, and have to have been compiled by the round that checks them.
`paal/tests/test_finished_frame_lineno.py` has it, as an expected failure; CAVEATS.md does not yet.

## What a busy machine does to the tests

Run three at a time beside a full soak, a fuzz run and the instrumented runs above, the JIT suite fails tests it
passes alone. All of these are waits that end, not answers that differ:

- the two "a hot loop is interruptible" tests give a subprocess thirty seconds;
- `test_generators_match_the_interpreter` expects every function optimized after a fixed number of calls;
- rote's tests waited a minute for a function's turn in the compile queue (five now), and the fuzz's does;
- `test_a_session_with_workers...` counts worker processes with a system-wide `pgrep`, and so counts another
  run's;
- `test_many_classes_are_remembered_at_once` wants 48 of 64 classes in a hashed table and got 47 once: over forty
  processes the count was 64 in thirty-five and as low as 52 - a tail, with or without the rote engine in the
  process.

One of them is this work's: a session of another engine now has shared functions counted and compiled again
(docs/66), so a test that runs after a test of the other engine, in the same process, starts with a longer queue
than it used to.

And two tests failed on their own, busy machine or not - each passed only when some other test had run before it
in the same process. `test_opto.py::test_opto_is_a_distinct_tier_sharing_the_pipeline` and
`test_specialize.py::test_constant_operand_folding` write `int`'s address into feedback words by hand; since
docs/63 a readout resolves a word against the types the recording code *noted*, and nothing had noted `int`
unless an earlier test's instrumented code had seen one. Each was the first test a worker ran, once the tests
added here had shifted which worker ran what. They note the type themselves now.
