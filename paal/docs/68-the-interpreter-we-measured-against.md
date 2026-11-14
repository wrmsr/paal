# 68. The interpreter we measured against

*2026-11-13. docs/66 said the rote engine runs the bench workloads in 0.91x of the interpreter's time. Run somewhere
else, the same command said 1.33x on the glue suite. Both are right: the interpreter in the development container
was built with plain `./configure`, and a CPython built the way anyone ships it - `--enable-optimizations
--with-lto` - runs these workloads one and a half times faster. Against that one rote is at 1.13x (1.27x on the
glue), and the built-in engine's optimizing tier at 0.64x where it was 0.52x, slower than the interpreter on six
of the 28 workloads where it was on one. Every timing in the
write-ups before this one was taken on the slow interpreter. The container's venv is on a release build now and
the bench tools say which interpreter they ran on. The tests pass on it. Its first full soaks each lost a module
to a crash, both seen before: one was the runtime's - an exception raised with no memory left for its traceback -
and is fixed, with a second of the same family found beside it; the other is CPython's test hook racing any second
thread, which the soak now sidesteps.*

## What was wrong

The container's Python was pyenv's `3.14.10t`, and pyenv builds with `./configure` and nothing else unless told:
`-O3`, no profile, no link-time optimization. The symptom had been in a test for a day -
`test_a_loop_stepped_under_the_interpreter_and_the_jit` had to accept `_PyEval_EvalFrameDefault.localalias.
lto_priv.0` for the name of the interpreter's loop, because on another machine that is its name.

Three builds of the same source (`ref/cpython`, v3.14.10, all `--enable-shared --disable-gil`, GCC 13.3):

| build | configure adds | the loop's symbol |
|---|---|---|
| plain (what the container had) | | `_PyEval_EvalFrameDefault` |
| LTO | `--with-lto` | `_PyEval_EvalFrameDefault` |
| PGO+LTO | `--with-lto --enable-optimizations` | `_PyEval_EvalFrameDefault.localalias.lto_priv.0`, and a `.cold` part |

The local alias is `-fno-semantic-interposition`'s doing, which configure adds only with `--enable-optimizations`:
so the name that gave it away means profile-guided *and* link-time, not link-time alone.

## What it does to the numbers

`python -m paal.rote.bench glue glue2 game`, the same tree, the three interpreters one after another on an idle
machine (geometric means over the 28 workloads; the plain build's are docs/66's, reproduced):

| interpreter | ceval, against PGO+LTO's | rote, against PGO+LTO's | rote / ceval |
|---|---|---|---|
| plain | 1.55x slower | 1.25x slower | 0.91x (0.66x to 1.33x) |
| LTO alone | 1.71x slower | 1.27x slower | 0.85x |
| PGO+LTO | | | **1.13x** (0.85x to 1.72x); again 1.13x |

Link-time optimization alone makes this interpreter slower than no optimization at all; the profile is what a
release build is. And the engine gains from it too - more than a third of the instructions it executes are
libpython's - but less than ceval does, so the ratio moves by a fifth.

Against the PGO+LTO interpreter, nanoseconds a call:

```
interpreter: CPython 3.14.10t, built with PGO and LTO
workload             ceval ns      rote ns  rote/ceval  compiles
----------------------------------------------------------------
attr_sum                 7017         7156       1.02x         1
method_sum               9825        13704       1.39x         2
filter_map               9392        12110       1.29x         2
slots_dot               19271        28188       1.46x         2
bimorphic               14482        18680       1.29x         3
dict_get                 9185         8093       0.88x         1
call_chain              19633        33843       1.72x         4
make_objects            27851        32311       1.16x         2
kw_calls                14851        14299       0.96x         2
fstrings                32186        37329       1.16x         1
dict_items               4839         5445       1.13x         1
type_checks             13677        16716       1.22x         1
abc_checks             152790       157625       1.03x         3
gen_pipeline            29772        45643       1.53x         5
await_chain            139105       186060       1.34x         4
try_except              25991        29184       1.12x         1
str_methods             22816        23750       1.04x         1
attr_update              6726         7134       1.06x         1
nbody                 3278645      3404661       1.04x         6
fannkuch              6502681      6601895       1.02x         1
spectral_norm         5097558      6176291       1.21x         4
binary_trees          2012424      2164598       1.08x         3
fasta                 1006896      1176500       1.17x         5
mandelbrot            2742307      2461272       0.90x         2
ray_dc                2034281      1724214       0.85x        12
ray_nt                2370853      2659506       1.12x        12
records                839974       735025       0.88x         7
scheduler              759979       869675       1.14x        13
----------------------------------------------------------------
geometric mean                                   1.13x
```

By suite: 1.27x on the glue, 1.15x on glue2, 1.03x on the programs. The first seven lines are the table that was
run elsewhere: 1.33x there; 1.30x, 1.27x and 1.25x in three runs here, and that machine's ceval column within 12%
of this one line for line - where against the plain build's it is 20 to 60% faster.

The built-in engine, `python -m paal.tools.bench glue`, `glue2` and `game`, on both interpreters (the optimizing
tier's time over ceval's, geometric means and ranges):

| | plain interpreter | PGO+LTO |
|---|---|---|
| glue | 0.50x (0.33x to 0.72x) | 0.64x (0.40x to 0.84x) |
| glue2 | 0.69x (0.17x to 1.06x) | 0.80x (0.19x to 1.35x) |
| the programs | 0.40x (0.05x to 0.93x) | 0.51x (0.07x to 1.05x) |
| all 28 | 0.52x | 0.64x |
| workloads where it is slower than ceval | 1: `gen_pipeline` | 6: `try_except` 1.04x, `fasta` 1.05x, `fstrings` 1.06x, `kw_calls` 1.07x, `await_chain` 1.18x, `gen_pipeline` 1.35x |
| the baseline tier, all 28 | 2.2x slower than ceval | 2.2x slower |

Its optimized code leans on libpython least, so it gains least from a better libpython (on the glue it is itself
1.16x faster on the release build, where ceval is 1.48x faster): nearly twice the interpreter's speed over the 28
workloads was against the slow interpreter; against a release build it is a little over one and a half times,
and a fifth of the workloads have crossed to the wrong side of 1.00x.

## The counts were right; the clock was what misled

docs/66 counted instructions because timings on a shared machine swing, got 1.01x of the interpreter's count on
the programs and 1.15x on the glue, and then read its timings - 0.91x - as the better news ("an unrolled function
has no indirect jump to mispredict"). Counted again under the PGO+LTO interpreter (`python -m paal.rote.steps glue
glue2 game`):

```
interpreter: CPython 3.14.10t, built with PGO and LTO
workload               ceval        rote  rote/ceval    generated  libpython    runtime
----------------------------------------------------------------------------------------
attr_sum              115323      138293       1.20x        92293      39141        482
method_sum            166323      224957       1.35x       113573      40096      64164
filter_map            150904      216454       1.43x       126866      19616      64095
slots_dot             285760      367315       1.29x       176614     101502      68764
bimorphic             207817      252699       1.22x       114321      65584      64082
dict_get              140657      151839       1.08x        98774      48711        521
call_chain            318035      448837       1.41x       168919      75158     191313
make_objects          369981      399771       1.08x       108663     142455     117496
kw_calls              202440      248732       1.23x        88418      51370      93672
fstrings              424833      486685       1.15x       155506     273308      17118
dict_items             80044       94186       1.18x        35286      49224       1809
type_checks           215050      259166       1.21x       180089      66509        513
abc_checks           1688616     1750726       1.04x       303288    1158785      84752
gen_pipeline          441266      600737       1.36x       252790     152361     172345
await_chain          1737686     2176854       1.25x       482002    1007079     545003
try_except            312976      354266       1.13x       121251     183096      12108
str_methods           291718      313715       1.08x       147072     150096        554
attr_update           108792      130273       1.20x        75625      33807      12164
nbody               36153807    40123477       1.11x     19729961   12925567    2853768
fannkuch            72618939    72340994       1.00x     28564185   36254153    2120987
spectral_norm       61932614    75602757       1.22x     31478327   29138617    8990659
binary_trees        28463669    36933876       1.30x     14437434    3558652   18325829
fasta               11525028    13908874       1.21x      5171330    6014781    1192554
mandelbrot          34718573    37172293       1.07x     15187499   16547782     276098
ray_dc              23301799    20634525       0.89x      7114732    7085468    4643219
ray_nt              25726587    29608800       1.15x      6176128   15868020    4855546
records              9799317     8485019       0.87x      2712164    2682603    2576965
scheduler            9089107    10379290       1.14x      4556642    2371673    3017701
----------------------------------------------------------------------------------------
geometric mean                                 1.16x
```

| | instructions, rote / ceval | time, rote / ceval |
|---|---|---|
| glue | 1.28x | 1.27x |
| glue2 | 1.17x | 1.15x |
| the programs | 1.09x | 1.03x |

On a release build the two measures agree: within 0.02 on the glue suites, 0.06 on the programs. The profile takes a
tenth off the interpreter's instruction count (3% to 16% by workload) and a third off its time: what it buys is
mostly not fewer instructions but the ones that run laid end to end and the ones that do not moved out of the way.
The plain build's ceval executed about the right number of instructions slowly, and a ratio of times against it said
so about the wrong side. The counts docs/66 took were the honest number all along.

Where the instructions are, is where they were said to be. `call_chain` (1.72x) makes 600 calls a run of the
workload, and 43% of what the engine executes for it is three functions of the runtime (`python -m paal.rote.steps
glue call_chain --where`): `paal_rt_eval_pushed_frame`, `paal_call_function_direct` and `paal_call_py`, 318
instructions a call between them, where ceval pushes a frame and carries on in the loop it is already in. Every
workload at 1.29x or over spends between 19% and 43% of its instructions in the runtime - `slots_dot`,
`await_chain`, `bimorphic`, `method_sum`, `gen_pipeline`, `filter_map`, `call_chain` - and none of the nine that
spend under 4% there is over 1.22x. It does not hold the other way: `kw_calls`, `records`, `ray_dc` and
`binary_trees` spend as much there and are between 0.85x and 1.08x, where the interpreter's own way of making
those calls, or of allocating what they return, costs it as much. That path is the shared runtime's - the baseline
tier's too.

## The tests on the release build

The venv is rebuilt on the PGO+LTO interpreter, `_rt` rebuilt against it:

| | result |
|---|---|
| `pytest paal -n 32` | 3022 passed, 135 skipped, 11 xfailed |
| `pytest paal/tests --engine rote` | 308 passed, 289 skipped, 3 xfailed |
| `make check` | clean |
| `python -m paal.tools.soak`, and with `--engine rote` | 24 modules, 0 differing (1 known), each |
| `python -m paal.tools.soak --full` | 109 modules, **1 differing**: `test_bytes`, a dead process |
| `python -m paal.tools.soak --full --engine rote` | 109 modules, **1 differing**: `test_str`, a dead process |

(The same two suite commands on the LTO-only build: 3022 passed and 308 passed.)

## What the full soaks died of

Neither is new, and neither is this interpreter's: each had been met once on the plain build (docs/62 the second,
docs/65 the first). Whether a soak meets them is timing - what has been compiled by the round that runs the test,
and what the compile thread is doing at that instant - and a different interpreter is different timing. That
both turned up on the first run here is not evidence that they are likelier on it.

**`test_bytes`, the built-in engine: a segmentation fault in `paal_push_exc_info`, called from generated code.**
`test_resize_error` resizes a bytearray inside a `with` block while `_testcapi.set_nomemory` fails every
allocation in the process, and expects `MemoryError`. docs/65 had this reproduced - compile the test function
first and it dies every time, on trees before that work too - and left it as "a native runtime exception-path
problem". The path:

1. `ba.resize()` fails; the generated code goes to its landing pad, as ceval goes to `error:`;
2. the pad's first call is `paal_traceback_here`, which enters the frame in the exception's traceback. That takes
   the frame object, which this frame does not have yet - an allocation, which fails;
3. CPython's `_PyFrame_MakeAndSetFrameObject` then *drops the exception being raised* and leaves the allocation's
   own `MemoryError` in its place. ceval carries on with that one. But the runtime reaches the frame object
   through `PyThreadState_GetFrame` - the one exported way to it - and that function, when it gets nothing,
   *clears the error too*;
4. the pad takes "the raised exception" - there is none, so NULL - and pushes it for the handler, whose first
   instruction, `PUSH_EXC_INFO`, dereferences it.

`paal_traceback_here` now leaves an exception set whatever happened in it: the `MemoryError` ceval would have,
and - as ceval's `error:` does before anything else - a `SystemError` for an error return with nothing set, which
until now would have been the same segfault. It is the shared lowering's pad, so both engines had it (under rote
one call does not show it: a function's first calls leave for the interpreter part-way).
`paal/tests/test_raise_without_memory.py` is the reproduction (it fails without the fix under either engine), and
CPython's two tests - `test_str`'s `test_replace_oom` is the other - pass forty times over with their functions
compiled in advance.

**`test_str`, the rote engine: the compile thread, dead inside `_testcapi`'s `hook_ffree`.** Not the JIT's
code: the caveat docs/62 found (CAVEATS.md, "Compilation runs on its own thread"). The same hook is swapped into
and out of the process's allocators with `PyMem_SetAllocator`, which copies five words while other threads read
them; a thread that frees something at that instant can call the new function with the old context - NULL - and
that is where it died, in pyqbe, clearing a block's lists. Two plain threads do it, with no JIT anywhere: one
building lists while the other switches the hook on and off died in two runs of three.

But it was no longer a rarity to shrug at. With the runtime fix in, the built-in engine's next full soak lost
`test_str` to it, and twelve full-mode runs of just `test_str` and `test_bytes` lost `test_bytes` seven times (five
of eight under the built-in engine, two of four under rote - six with the hook's frame on the stack, one that died
too hard to print a stack; "once in seven" was docs/62's count on the plain build). A soak that dies every other run
finds nothing else. So the harness no longer swaps: `paal.testing.keep_allocation_hook_in()` installs the hook once,
before there is a second thread, failing nothing, and replaces `_testcapi.remove_mem_hooks` with a call that sets
the hook's counters back to that - which is all `set_nomemory` itself does when the hook is already in. The tests
get what they ask for, allocations failing between the two calls in every thread, the compile thread's too, and no
table changes under anybody. The soak calls it in both runs. The same twelve runs after: twelve clean.

**And a third, found making that work.** The replacement for `remove_mem_hooks` is a Python function, called
while every allocation fails - and under paal the first call of a function failed with `MemoryError`. The
eval-frame hook keeps a small state per code object, made the first time one of its frames comes by, and queues a
compile request when the count is reached; when either allocation failed, the hook returned NULL. That is a
`MemoryError` out of a call the interpreter would simply have made - it needs no memory to run a frame that is
already pushed - and worse, the frame was neither run nor cleared: its arguments were never released, and a
generator resumed that way stayed "already executing" for good. A program's `except MemoryError:` that calls a
function it has not called before is exactly who meets this. Now the JIT's wants are the JIT's: no state, or no
room in the queue, and the interpreter runs the frame; a first compile that could not be queued is asked for again
by a later call; and the exception a frame is being resumed with (`gen.throw()`) is put aside and put back,
where a `MemoryError` raised on the way used to replace it. `paal/tests/test_first_call_without_memory.py` runs
one script with paal and without: forty first calls raised `MemoryError` and kept forty references before; the
same output as the interpreter's now.

After the fixes (the suite has four more tests in it):

| | result |
|---|---|
| `pytest paal -n 30` | 3025 passed, 135 skipped, 11 xfailed |
| `pytest paal/tests --engine rote` | 311 passed, 289 skipped, 3 xfailed |
| `python -m paal.tools.soak --full` | 109 modules, 1 differing (1 known), 19.5 min: `test_json`, below |
| `python -m paal.tools.soak --full --engine rote` | 109 modules, 0 differing (1 known), 21.0 min |

`test_json` is docs/67's deep generator chain - a chain of 5,000 suspended generators built in the interpreter and
resumed once their functions have native code - dying where it died on the plain build; it has its expected
failure in the suite, and is as open as it was. So is docs/67's other one, a finished frame's line. And still
open from docs/65, not met here: `test_generators`' `test_raise_and_yield_from` lets a `KeyboardInterrupt` escape
when its generators have been compiled first.

## What changed

- **The bench tools name the interpreter.** `paal.tools.bench`, `paal.tools.bench_pyqbe`, `paal.rote.bench` and
  `paal.rote.steps` print a line before their table - `interpreter: CPython 3.14.10t, built with PGO and LTO` -
  and, on anything not built with `--enable-optimizations`, that it is not a release build and that a ratio against
  it flatters the JIT (`paal/tools/interpreter.py`). A table pasted into a write-up carries what it was measured
  against.
- **The runtime**: the traceback helper always leaves an exception set, and the hook runs a frame in the
  interpreter when it cannot allocate its own bookkeeping (above).
- **`paal.testing.keep_allocation_hook_in`**, used by the soak and by the tests that fail allocations.
- **docs/66** has its headline corrected and its numbers section marked.
- **Not re-measured:** everything else. Every "x the interpreter" in docs/24 to docs/66 was against the plain
  build and is too kind - by a quarter where it is the optimizing tier's (0.52x for 0.64x above), by more where
  the code compared leans on libpython less than that. Compile times (docs/64, docs/65) are pyqbe's, which is
  Python, so they are the slow interpreter's seconds: `python -m paal.tools.bench_pyqbe` takes 13.6 s on the plain
  build and 10.7 s on this one. Ratios between two of our own versions on one interpreter - 3.6x faster compiles,
  a tier against a tier - are not much affected.

## The builds

```
cd <build dir> && <cpython>/configure --prefix=$P --enable-shared --libdir=$P/lib --disable-gil \
    LDFLAGS="-L$P/lib -Wl,-rpath,$P/lib" LIBS="-L$P/lib -Wl,-rpath,$P/lib" CPPFLAGS="-I$P/include" \
    --with-lto --enable-optimizations && make -j22 && make install
$P/bin/python3 -m venv .venv && .venv/bin/python -m pip install -r requirements-dev.txt && make build
```

Eleven minutes with the profile run, four without. In the container they are `~/.pyenv/versions/3.14.10t-pgo-lto`
(the venv's) and `3.14.10t-lto`; pyenv's own `3.14.10t` is still the plain build, and `make venv` still names it.
With pyenv itself the equivalent is `PYTHON_CONFIGURE_OPTS='--enable-shared --enable-optimizations --with-lto'`.
