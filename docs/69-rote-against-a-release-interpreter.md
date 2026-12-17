# 69. rote against a release interpreter

*2026-11-14. Six hours on making the rote engine (docs/66) fast, measured for the first time against the interpreter
people run (docs/68). It started at 1.08x of that interpreter's time over the 28 bench workloads and ends at 0.94x;
in instructions executed, 1.18x to 0.97x on the two glue suites. Most of what was wrong was not rote's: the register
allocator moved every long-lived value off its register and back around every call, the frame's two bookkeeping
fields were stored at the end of every block, every reference count and every loop's back-edge tested two things by
building two booleans and and-ing them, and a call from native code went through three C functions. All of that is
shared, so the built-in engine has it too: its optimizing tier executes 0.66x of ceval's instructions on those
suites where it executed 0.79x, and is 5% faster by the clock. Two tools came of it - `python -m paal.rote.micro`,
which says what each Python construct costs against the interpreter, and `paal.rote.steps --engine builtin`.*

## Where the instructions were

`paal.rote.steps` had said the engine executed more instructions than ceval and where they were by region. What it
could not say was *which* instructions. Three views answered that, the first two with scratch scripts over
`paal.tools.footprint`'s trace and the third a tool now:

- **By kind, in the generated code.** Of what rote's code executed for `attr_sum`, 27% was register-to-register
  moves and another 7% reloads of spilled values; 4% was stores of `frame->stackpointer`. `call_chain`: 27% moves,
  5% `push`/`pop`, 5% `movabs`.
- **By function, outside it.** `call_chain` spent 43% of its instructions in three functions of the runtime, 319 a
  call; `gen_pipeline` 23% in the eval-frame hook, a hundred-odd a resume, and 5% calling the runtime for a
  periodic check on every trip round a generator's loop.
- **By construct** (`python -m paal.rote.micro`): fifty loop bodies, each single-stepped at two loop counts, so
  that an iteration's cost is exact and the loop's own is taken off. At the start a plain call was 30 instructions
  over ceval's and everything that is not a call was under it; a property read was 2.8 times ceval's, and a
  generator's resume 1.4 times.

And the interpreter's side, since the question was how PGO+LTO's ceval "turns out": for `call_chain` it runs
197,502 instructions in `_PyEval_EvalFrameDefault` and 37,995 in `_PyEval_FrameClearAndPop` - a Python call and
its return are some 280 to 320 instructions all told (`micro`: `f1(i)` is 325 an iteration), of which the frame's
teardown is 63. There is no trick in it to copy. Its loop keeps five values in registers for the whole function,
stores the stack pointer to the frame only around calls that can look, and tests one thing per branch. The
generated code was doing none of the three.

## What changed

**The call, in one piece** (`_rt`). A plain Python function called with exactly its positional parameters, into
native code, went `paal_call_py` -> `paal_call_function_direct` -> `paal_rt_eval_pushed_frame`: three prologues,
three readings of the callee. `paal_rt_call_py` makes every test those three make, once, before anything is
touched - the shape and the frame's size read off the code state, which has them from the code - then pushes the
frame and enters the callee: 319 instructions a call to 216. A generator's or a coroutine's function goes the same
way to `paal_rt_make_generator`. Anything else is the general call, as it was.

**Frame-state stores, where something can look** (`cpy/passes.py: sink_frame_stores`). `frame->stackpointer` and
`frame->instr_ptr` matter only to what can look at the frame: a call (Python code, a collection - another
thread's stops this one only inside a call - a traceback), a return, a load of the field. The eager lowering
stored them at the end of every instruction, and the existing pass dropped a store overwritten later *in its
block*; but a rote function is mostly blocks - a guard, a form's test, an inline reference count each end one. The
new pass runs after the other runtime ops are expanded, so that a close's deallocating call is a call on its own
cold path, and holds each store back along every path until an observer is reached; a store only a cold path needs
is made on that path, on an edge of its own where the edge's source has another way to go. A call not handed the
frame leaves the fields as stored.

**pyqbe: the register a temporary is never moved off** (`rega.py`). The spiller records, per temporary, the
registers something else takes while it is live - every caller-save register for one that lives across a call.
QBE consulted that only when the temporary's *hint* was busy. But a hint is where a value came from or goes to
once: a parameter's register, an argument's. A function's five parameters (thread state, frame, code state, thread
id, bytecode) live across every call it makes, and each was moved off its argument register before every call and
back after - and the allocator then "chased the hint" whenever the register freed up. Now a free register outside
the record wins over the hint, and a hint inside it is not chased.

**pyqbe: a block ends where its successor begins** (`rega.py: _seed`). A block's end-of-block register map was
built from each temporary's memory of its last register; a block allocated in between - a cold one, where that
register was taken - changes the memory, and the next block disagrees with its own successor: a move, or a
rotation of three, on an edge the hot path takes every time. A temporary live out of a block now takes the
register its already-allocated successor has it in, the successor that is not cold first.

**pyqbe: `lea`** (`amd64/lea.py`). A three-address integer add was a `mov` and an `add`. It is a `lea` where the
flags the `add` would have set are not read - the selector branches on an addition's own flags, so not everywhere.

**One test per branch.** The loop back-edge's "something pending, or the instrumentation version moved, or the
countdown ran out" was three compares or-ed into a boolean; the eval breaker *is* the version when nothing is
pending, so it is one compare and the countdown's own. The inline reference count's "this thread's object, and a
count the inline path may change alone" was two compares and-ed (docs/53, for fewer blocks); it is two branches to
one slow arm, four instructions fewer on every reference count the inline path handles.

**A generator's resume is not an invocation's first back-edge.** The countdown starts at 1 so that the first
back-edge of every invocation calls the runtime (a quiescent state, the monitoring test). A generator's loop that
yields once an iteration is entered once an iteration, and called every time round. Its countdown starts where
the others restart; the resume, which comes through the runtime, reports the quiescent state there.

**A constant operand is not tested** (`rote/host.py: constant_operand`). `x + 1`: the specialized form guards both
operands' types, and ceval tests the `1` every time, because its instructions do not know one another. Unrolled,
they do: where the instruction before, in the same block, pushed the operand as a constant of the type, the guard
is not emitted.

## What it came to

rote, against the PGO+LTO interpreter, the tree as synced at the start (d6f5bbf) and at the end. Instructions:
`python -m paal.rote.steps glue glue2` (exact). Time: `python -m paal.rote.bench glue glue2 game`, the machine
otherwise idle - once at the start, the middle of three runs at the end (0.95x, 0.94x, 0.94x overall).

```
workload           instructions, rote/ceval     generated instructions       time, rote/ceval
                       start            end        start           end      start         end
----------------------------------------------------------------------------------------------
attr_sum               1.40x          0.88x        82413         53948      0.92x       0.88x
method_sum             1.31x          0.97x       103029         70386      1.18x       0.96x
filter_map             1.39x          1.06x       118607         80088      1.22x       0.96x
slots_dot              1.22x          0.97x       158343        109147      1.15x       0.98x
bimorphic              1.18x          0.90x       104453         70764      1.15x       0.86x
dict_get               1.08x          0.79x        89254         57545      0.80x       0.72x
call_chain             1.35x          1.04x       152631        107183      1.54x       0.96x
make_objects           1.01x          0.99x       100754         68143      1.17x       1.12x
kw_calls               1.19x          1.07x        79700         55209      1.16x       1.03x
fstrings               1.12x          1.00x       143780         90815      1.09x       1.01x
dict_items             1.15x          1.03x        34640         22773      1.23x       1.08x
type_checks            1.14x          0.87x       165750        107045      1.14x       0.90x
abc_checks             1.01x          0.96x       256732        177828      1.01x       0.98x
gen_pipeline           1.30x          1.06x       222643        143543      1.55x       1.23x
await_chain            1.23x          1.11x       464001        310054      1.31x       1.20x
try_except             1.12x          0.96x       110877         66786      1.09x       1.02x
str_methods            1.06x          0.89x       141241         93252      0.93x       0.87x
attr_update            1.14x          0.93x        70954         42054      0.99x       0.88x
nbody                                                                       0.99x       0.89x
fannkuch                                                                    0.99x       0.91x
spectral_norm                                                               1.10x       0.96x
binary_trees                                                                1.08x       0.83x
fasta                                                                       1.12x       1.03x
mandelbrot                                                                  0.91x       0.85x
ray_dc                                                                      0.84x       0.77x
ray_nt                                                                      1.13x       1.07x
records                                                                     0.81x       0.73x
scheduler                                                                   1.08x       0.96x
----------------------------------------------------------------------------------------------
geometric mean         1.18x          0.97x                                 1.08x       0.94x
```

By suite, time: glue 1.12x -> 0.90x, glue2 1.14x -> 1.02x, the programs 1.00x -> 0.89x. Generated instructions fell
by 34% (geometric mean over the 18), the runtime's by 17% in all.

The ten programs' instructions at the end (`python -m paal.rote.steps game`; docs/68 counted them at 1.09x, two
days of pyqbe work ago - this block's and docs/67's on QBE code quality):

```
interpreter: CPython 3.14.10t, built with PGO and LTO
workload               ceval        rote  rote/ceval    generated  libpython    runtime
----------------------------------------------------------------------------------------
nbody               36154036    32901581       0.91x     12507870   12926020    2853422
fannkuch            72572119    61489917       0.85x     17702591   36265208    2120916
spectral_norm       61932616    60666262       0.98x     19182300   29137443    6352122
binary_trees        28463669    26949294       0.95x      9788709    3558384   12990289
fasta               11525210    11546100       1.00x      3117139    6014915     883403
mandelbrot          34718573    32144581       0.93x     10223477   16547567     212185
ray_dc              23306102    17691917       0.76x      4562917    7087588    4250691
ray_nt              25723384    26895854       1.05x      3978242   15867388    4341286
records              9800566     7246381       0.74x      1708691    2683170    2340978
scheduler            9089809     8252770       0.91x      2945085    2385410    2484036
----------------------------------------------------------------------------------------
geometric mean                                 0.90x
```

All 28 by count, then: 0.94x of the interpreter's instructions, where docs/68 had 1.16x.

Still over the interpreter by the clock: `gen_pipeline` 1.23x and `await_chain` 1.20x (resumes), `make_objects`
1.12x, `dict_items` 1.08x, `ray_nt` 1.07x (named tuples: every field read is the generic attribute load), and
`kw_calls`, `fasta`, `try_except`, `fstrings` within 3%. The call-heavy ones run their instructions slower than
ceval runs its own - `make_objects` is 0.99x by count - which is a call through two indirect branches and a
C function's frame where the interpreter stays in one loop.

What the generated code is, apart from what it executes (`python -m paal.rote.census --bench glue glue2 game`, 249
functions, 2,875 sites): 2,730,294 bytes of machine code at the start, 2,148,000 at the end - 949 bytes a site to
747. And pyqbe's own corpus, 43 captured functions of both engines (`paal/pyqbe/tests/jitcases`, goldens
regenerated with each change): amd64 226,018 instructions to 168,647, of them register-to-register moves 71,505
to 18,073; arm64 346,539 to 292,283, moves 70,783 to 18,391. `python -m paal.tools.bench_pyqbe`: 13.9 s to 12.9 s -
there is less to emit.

## The built-in engine

Everything above but the last item is shared, and the built-in engine's code is better by it:

`python -m paal.rote.steps glue glue2 --engine builtin`, start and end:

```
workload          instructions, builtin/ceval     generated instructions
                        start             end        start           end
------------------------------------------------------------------------
attr_sum                0.86x           0.69x        63495         45029
method_sum              0.73x           0.56x        82708         55899
filter_map              0.88x           0.62x       106116         67954
slots_dot               0.68x           0.61x       127448         85938
bimorphic               0.63x           0.49x        88962         61032
dict_get                0.91x           0.74x        77740         52862
call_chain              0.47x           0.39x        97194         71528
make_objects            0.79x           0.75x        67861         47160
kw_calls                1.12x           0.99x        64930         49799
fstrings                1.05x           0.95x       125093         83974
dict_items              0.95x           0.75x        23121         17603
type_checks             0.62x           0.46x       113203         77498
abc_checks              0.20x           0.17x       148579        105093
gen_pipeline            1.21x           1.02x       203050        140162
await_chain             1.13x           1.07x       383026        277477
try_except              1.00x           0.92x        73901         50064
str_methods             0.96x           0.83x       113161         78092
attr_update             1.00x           0.81x        60299         38832
------------------------------------------------------------------------
geometric mean          0.79x           0.66x
```

By the clock (`python -m paal.tools.bench glue`, `glue2`, `game`; twice on each tree, the better of the two taken
for each number): the optimizing tier's time over ceval's, geometric mean of the 28, 0.64x to 0.60x - its own
nanoseconds 5.5% fewer. The baseline tier's are what they were, 1.00x over the 28; single workloads of it moved by
up to 13% either way between runs, so they were counted instead: one call of `call_chain` under the baseline tier
alone is 642,372 instructions on the starting tree and 619,332 on this, `dict_items` 123,402 and 118,566,
`dict_get` 294,436 and 285,050, `filter_map` 600,790 and 586,646 - the runtime's and libpython's shares the same
to within a hundred, the generated code's smaller. (Its code is mostly calls into the runtime, which most of this
did not touch.)

One number went the wrong way by the clock, and is not explained: `binary_trees` under the optimizing tier. It
executes 6% fewer instructions than it did (27,554,921 to 25,844,488 - the generated code's 11.3M to 9.6M, the
runtime's known-call path identical to the instruction), and `paal.tools.bench` times it 3% to 10% slower,
1.53 ms to 1.58-1.70 ms, run after run. Crossing the old and new Python with the old and new `_rt` puts it in the
runtime's binary: old code on the new `_rt` is the slow one, new code on the old `_rt` the fastest of the four.
But the functions it runs there - `paal_call_known`, `paal_rt_eval_pushed_frame_known` - execute the same
instructions in both, branch for branch; aligning functions, `-O2`, no partial inlining and putting the deopt
hand-off back inline each left it slow; and shifting the *old* source's layout alone (an unused function, an
alignment flag) moved the same timing by up to 5%. Settled, it makes no deopts and no compiles in either. So: a
layout effect in a recursion sixteen deep through two C frames a level, of the size a layout effect has on this
machine, and the one workload of the 28 where the built-in engine is not at least as fast as it was.
(`bimorphic`, which the last run also had 13% slower, is bistable on both trees - 6.6 to 9 microseconds from run
to run, and once 16 - by which class the plan met first.)

## What was tried and is not in

- **Allocating hot blocks before cold ones.** A little better where it ran (attr_sum 71,634 -> 68,435 generated
  instructions), 2% more code over the JIT corpus; the successors' maps do the same job with less.
- **Spill cost zero for uses in cold blocks.** Neutral here as docs/67 (QBE code quality) found it on the HTTP
  parser: dict_get 3% worse, method_sum 1% better.
- **A callee-specialized entry in generated code** - the frame pushed and torn down with the callee's constants,
  the caller's site caching it. Sized, not built: the checks a call cannot shed (is this the current compile, is a
  tier-up armed, is monitoring on, is there room) are most of the 216 instructions, a cache keyed on the callee
  needs the callee kept alive, and `micro` says a plain call is by now within 15 instructions of ceval's.
- **A property read without the detour.** `x = p.prop` is 834 instructions to ceval's 300: with a hook installed
  CPython refuses to specialize it, and the generic path is `PyObject_GetAttr` -> the descriptor -> a vectorcall ->
  a frame pushed by CPython -> the hook. A direct path wants `_PyObject_SetAttributeErrorContext` for the getter
  that raises, which libpython does not export; transcribing it was not a thing to rush. The largest single
  thing left.

## What is left, by `micro`

`python -m paal.rote.micro`, the rows more than 15 instructions over ceval, and the total of all fifty:

```
interpreter: CPython 3.14.10t, built with PGO and LTO
construct              ceval      rote     over    rote/ceval    (instructio
--------------------------------------------------------------
pass                   226.0     224.4     -1.6         0.99x
attr_property          300.0     834.3   +534.3         2.78x
call_py_kw             535.5     605.5    +69.9         1.13x
call_method            336.0     358.0    +22.0         1.07x
call_class            1124.1    1191.2    +67.1         1.06x
call_list_append       202.2     234.8    +32.5         1.16x
build_tuple            307.6     333.7    +26.2         1.09x
fstring               2464.5    2528.7    +64.2         1.03x
for_gen               4110.6    5012.5   +901.9         1.22x
closure_load           334.0     353.7    +19.7         1.06x
all but `pass`       20458.8   19921.8   -537.0         0.97x
```

Beyond the property: a generator's resume (the hook is 121 instructions before the generator's code is reached,
and CPython's `gen_send_ex2` is on top of it); a call with keywords (the general binder, +70); instantiating a
class (+67); `list.append` (+32: `PyList_Append` where ceval appends inline under the list's lock). And in the
generated code itself, values live across a call beyond the five callee-saved registers x86-64 has to give: 10% of
`attr_sum`'s instructions are spills and reloads. ceval has a sixth, `rbp`; pyqbe keeps it for the frame.

## What the soaks found

Each change had the suites and a quick soak of both engines behind it before the next; a full soak of both ran
twice. The first full soak of the built-in engine had two differences, neither from this work, both worth what
they turned up:

- **`test_fstring`: "paal JIT thread did not stop".** The module evaluates an f-string of 65,280 expressions -
  650 KB of bytecode, run once - and with everything that runs compiled (the full soak's threshold of 1) it is
  queued. Its compile is twenty minutes: linear in the code, 39 seconds for an eighth-size one on the starting tree
  and this one alike. Nothing stops a compile in flight; every other function waits behind it; `shutdown()` waits
  thirty seconds and raises, and the soak's child died when the compile happened to be the one in flight at the
  end. Until pyqbe's CFG walks stopped recursing (docs/66) such a function failed in its first minute, of the
  recursion limit - so this is that change's, a day late. A code object over 32 KB of bytecode is now refused
  where it is decoded (`frontend.MAX_CODE_BYTES`, reason `too_large`, both engines): the largest function met in
  real code is `re`'s `_parse`, 8 KB.
- **`test_weakref`'s `test_callback_in_cycle_resurrection`**, every run in twelve, six of them on the starting
  tree, when the machine has cores to spare for compile workers. The first tier notes each type its recording code
  meets (docs/63) - a reference the compile thread gives up when it is next between compiles. The test makes a
  class, drops it, collects, and expects the class's weak reference to have called back. It is in CAVEATS.md now,
  and in the soak's known differences.

## Tests

On the final tree, the interpreter the PGO+LTO build:

| | result |
|---|---|
| `pytest paal -n 28`, the machine otherwise idle | 3116 passed, 139 skipped, 10 xfailed |
| `pytest paal/tests --engine rote` | 314 passed, 289 skipped, 2 xfailed |
| `make check` | clean |
| `python -m paal.tools.soak --full` | 109 modules, 0 differing (1 known) |
| `python -m paal.tools.soak --full --engine rote` | 109 modules, 0 differing (1 known) |
| every fuzz test with `PAAL_FUZZ_SEEDS=150`, each engine | 306 and 307 passed |
| `pytest paal/pyqbe paal/pyasm` | 2082 passed, 139 skipped, 7 xfailed (the goldens as regenerated) |

Run beside two full soaks, the suite fails two tests it passes alone - a hot loop interrupted by a signal within
thirty seconds, twice (docs/67, the soak's) - and did so at every step of this work. arm64 was compiled, for every
case of the corpus and the cross-architecture workload tests, and not run: there is no arm64 here. The register
allocator's two changes are not the target's; `lea` is amd64's alone.

(Two write-ups are numbered 67 - this branch's soak and the QBE code-quality work that landed beside it. docs/68
and this one mean the first where they say "docs/67" of the soak, and name the second by its title.)
