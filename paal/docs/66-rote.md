# 66. rote: ceval, unrolled

*2026-11-13. A second JIT engine beside the built-in one, behind the same hook, queue, compile threads and back end:
`paal.install(engine='rote')`. It compiles a function to what the interpreter would do for it, instruction by
instruction - the interpreter's own specialized instructions, reading the interpreter's own inline caches - and
leaves the specializing to the interpreter. 63 of CPython's 79 specialized instructions have fast paths. On the
28 bench workloads it ran at 1.13x of the interpreter's time (0.81x to 1.72x) - **corrected, docs/68**: this said
0.91x, which is against an interpreter built without PGO or LTO, one and a half times slower than a release build;
**and since, docs/69**: 0.94x of the release build's, after the work there -
executing somewhat more than the interpreter's number of instructions; CPython's own tests - 109 modules - run the
same under it as without it. On the way it found a use-after-free window in the built-in engine's attribute store, a
test that never tested the tier it named, why long functions silently stayed interpreted, and why
`gc.collect()` sometimes collects nothing.*

## What it is

The built-in engine learns a function by running an instrumented copy of it, and plans a second compile from what
that recorded (docs/18 on). Its first tier is slower than the interpreter, and one reason is that it unrolls the
wrong interpreter: each instruction's *generic* form, where ceval runs the specialized forms it has rewritten the
bytecode to - `LOAD_ATTR_INSTANCE_VALUE` for `LOAD_ATTR`, a type-version compare and one load for a dictionary
lookup.

rote unrolls the right one. It keeps no profile and makes no plan, because CPython has already done both, in the
bytecode: the specialized opcode at each instruction says what the interpreter learned there, and the inline cache
beside it holds what the specialized instruction's guards compare against. So:

- **A function is its bytecode, laid end to end.** Each instruction is lowered where it stands; nothing moves, nothing
  is inlined, values live where ceval keeps them - the frame's locals and operand stack. Any instruction boundary is
  a place the interpreter can take the frame over.
- **An instruction of an adaptive family is a *site*** (`paal/rote/site.py`): a test of the opcode that is there
  *now*, in the running thread's own copy of the bytecode; if it is a specialized member the code has a fast path
  for, that member's guards and its work; otherwise the instruction unspecialized.
- **A fast path is the specialized instruction's micro-ops, as CPython defines them.** `Python/bytecodes.c` defines
  `LOAD_ATTR_INSTANCE_VALUE` as `_GUARD_TYPE_VERSION + _CHECK_MANAGED_OBJECT_HAS_VALUES + _LOAD_ATTR_INSTANCE_VALUE +
  _PUSH_NULL_CONDITIONAL`, each with the cache entries it reads. rote has an *emitter* per micro-op
  (`paal/rote/uops/`) - a hand transcription of its body into paal's IR, the free-threaded branch of it - and takes
  everything about how they go together from the definitions, through pyops (`paal/rote/dsl.py`): which micro-ops,
  in what order, where each one's cache entries are. A form is supported when every micro-op of it has an emitter;
  one emitter serves every form that uses the micro-op (`_GUARD_TYPE_VERSION`: thirteen).
- **Nothing the interpreter learned is baked in but which members to expect.** The type version a guard compares
  with, the offset an attribute is read at, the keys version of a dict - each is read from the inline cache when the
  code runs, as ceval reads it. So the code cannot be wrong about the cache: it trusts the same words under the same
  opcode, written by the same thread. What the compile takes from the bytecode (`paal/rote/snapshot.py`) only
  decides which fast paths exist - a torn or stale read costs a fast path, never a wrong one.
- **The interpreter stays the one that specializes.** ceval's adaptive instruction counts down a counter in the
  cache and calls the specializer when it runs out; a specialized instruction whose guard fails goes back to the
  adaptive one. rote's site does the same arithmetic on the same counter - and where ceval would call the
  specializer, which is not a function an extension can call, it hands the frame to ceval at that instruction
  (the deopt exit of docs/22). ceval specializes it, at exactly the moment it would have, and finishes the call.
- **And the function is compiled again when the bytecode has moved on** (`paal/rote/engine.py`). The code asks for
  the look itself, where it has reason to expect one will find something: it has just handed an instruction to the
  interpreter, or it met a specialized form it could have had a fast path for. The engine then recompiles if some
  site has a form the code has no fast path for - keeping the forms it had behind the new ones, so that operands
  which go back and forth between two types are compiled for once.

So the two engines differ in kind. The built-in one bets - on types, on callees, on what is cold - and wins what
betting wins: inlined calls, unboxed loops, elided checks. rote bets nothing ceval does not: it is ceval without
the dispatch, with this back end's code where ceval has a C compiler's - a floor rather than a ceiling, and
something to hold everything else against.

## An exit is not free, so it is rationed

An exit costs the rest of the call its native code (there is no way back into a compiled function mid-flight).
ceval's own visit to its specializer costs it next to nothing, so it comes back to an instruction it can do nothing
with every time the counter runs out - at intervals that double to 4,096 executions, and then for good. Followed
faithfully, a loop of a million iterations would leave native code by its 4,096th. So a site rations its exits - in
the code, with nothing but the interpreter's own counter and two bytes beside the code (`paal/rote/stubs.py`,
`_ran_out`):

- the first time a thread's copy of the bytecode asks at a site, it exits: an untried instruction's counter says
  that it is one (it still has the backoff it warmed up with), and every thread has to specialize its own copy;
- after that the site has two exits (`EXIT_BUDGET`) - the site, not the compile: they carry over when the function
  is compiled again;
- with none left, it restarts the thread's counter at its longest backoff - what a specialization that failed does -
  and runs unspecialized. Every 255th time that happens, about once in a million executions, it has one exit again.

So no site is ever given up on - its operands may change next week - and none can cost much: a function with two
attribute sites the specializer can do nothing with (a `__getattr__`) takes at most six exits in its first 220,000
calls, where the counters alone would have allowed over a hundred (`paal/rote/tests/test_lifecycle.py` holds it to
that, and holds a pair of types alternating at one site to one compile; `test_stubs.py` calls the rationing itself,
on memory of its own, through every state it has).

One kind of instruction never asks at all: a `CALL` of a Python function or bound method. With an eval-frame hook
installed - paal's - the specializer refuses every form that would push the callee's frame inside ceval
(`CALL_PY_EXACT_ARGS` and its like; PEP 523), each time it is asked. That call is the runtime's own direct one
(`paal_call_py`, docs/42) either way.

And one thing is bounded outright: a function is compiled again sixteen times at the most (`MAX_RECOMPILES`). A
site keeps two forms; operands that go round among more could have it recompiled every time its ration allowed an
exit, for as long as the process lived - and the code a compile replaces is kept, because another thread may be
running it. After the sixteenth the function stays as it is, its sites following the opcode they find among the
forms they have.

## A settled function counts nothing

The runtime has a recompile counter per code object: armed, every native entry of the function counts itself, and
at the count the function is queued again. The first policy here kept it armed for good - look after 32 entries,
then four times as many each time nothing had changed, to a million. That is a store, on every call, to memory all
the threads calling the function share (the built-in engine arms it between its two tiers, and then never again),
and it showed the moment it was measured for:

```
$ python -m paal.rote.scaling          # one small function called from N threads; ns per call, per thread
threads   ceval ns    rote ns   rote, counter armed
      1       78.9       78.5                  89.1
      8       81.6       80.8                 669.5
     24       87.5       89.0                1081.5
```

(The third column is the same compiled code with the counter armed far ahead, as the first policy left it.) So
nothing arms the counter but the code, and only where there is something to look for (`stubs._request_look`):
where it exits, and where it meets a form it has room and emitters for and was compiled without - a thread whose
first call ran in the interpreter and specialized otherwise, say. The look is 32 entries later, the counter fires
once, and the engine does not re-arm it. A function whose sites have all found their forms, or spent their exits,
is never looked at again and writes nothing shared as it runs; the tool above fails if its entries are counted.

## What is its own, and what is borrowed

`paal/rote` is small because nearly everything under it was there:

| | |
|---|---|
| the eval-frame hook, per-code state, the compile queue and threads, code memory, the deopt exit | `_rt`, `runtime.py` - as they were |
| decoding a code object into blocks with stack depths and handlers | `baseline/frontend.py` |
| every instruction's *unspecialized* lowering, control flow, exception pads, generators | `baseline/lowering.py`, through a hook (below) |
| stackrefs, biased refcounts, frame state as IR, and their expansion | `cpy/` |
| MIR, and the back end | `mir/`, pyqbe, pyasm |
| CPython's instruction definitions, analyzed | `pyops/` |

`paal/rote` itself is 4,000 lines, and 3,600 of tests. Outside it 845 lines were added, in 21 files - 241 of
them C, and the tests and fixes of "What it found on the way" among them. What was broadened for it:

- **`paal/engines.py`**: a registry (`install(engine=NAME)`) and the protocol - an engine is handed each compile
  request the runtime takes off the queue.
- **`runtime.py`**: that hand-off (one test at the top of `_compile_one`; without an engine installed nothing
  changes), and four small methods an engine reports through.
- **`baseline/lowering.py`**: `site_hook` - asked first, at each instruction, whether it wants to lower it. rote's
  whole use of the baseline lowering is through one small adapter, `paal/rote/host.py`.
- **MIR**: byte and halfword stores (the counter is 16 bits, a budget 8). **`cpy`**: one more policy for where
  reference counts are inline - 'hot': everywhere but in cold blocks.
- **`_rt`** (C): `get_rote_layout` - 87 offsets, type addresses and constants, a line each; `get_bytecode_copies`
  (a code object's bytecode, every thread's copy - each thread specializes its own); `arm_tier_up` (set the
  recompile counter without attaching code: the scaling tool's). No helper of the generated code's was added:
  where a specialized instruction locks, or publishes with a release store - things the IR has no word for - its
  emitter calls the helper the built-in engine already had (`paal_store_attr_values`,
  `paal_store_subscr_list_int`, ...), or an exported CPython function.
- **the test harness**: `pytest paal/tests --engine rote` (`conftest.py`, `testing.py`, `tools/bench.py`'s wait)
  and `python -m paal.tools.soak --engine rote`.
- **sessions**: what one install session compiled, the next reuses as it is - when it is the same engine's.
  `_rt.install(fresh=True)`, which `install()` passes when the engine is not the last session's, has the runtime
  count each function again and hand it to the engine there is now (`paal/rote/tests/test_sessions.py`). Without
  it a function compiled by one engine was the other's for good: a test of the built-in engine that asserts the
  tier of contextlib's wrapper - one code object for every context manager in the process - failed whenever a
  test of this engine had run before it in the same process.

## What has a fast path

63 of the 79 specialized instructions of CPython 3.14, from 96 emitters:

| family | fast paths | without |
|---|---|---|
| `LOAD_ATTR` | `INSTANCE_VALUE` `SLOT` `WITH_HINT` `MODULE` `CLASS` `CLASS_WITH_METACLASS_CHECK` `METHOD_WITH_VALUES` `METHOD_NO_DICT` `METHOD_LAZY_DICT` `NONDESCRIPTOR_WITH_VALUES` `NONDESCRIPTOR_NO_DICT` | `PROPERTY` `GETATTRIBUTE_OVERRIDDEN` (1) |
| `STORE_ATTR` | `INSTANCE_VALUE` `SLOT` | `WITH_HINT` (2) |
| `LOAD_GLOBAL` | `MODULE` `BUILTIN` | |
| `LOAD_SUPER_ATTR` | `ATTR` `METHOD` | |
| `BINARY_OP` | `ADD_INT` `SUBTRACT_INT` `MULTIPLY_INT` `ADD_FLOAT` `SUBTRACT_FLOAT` `MULTIPLY_FLOAT` `ADD_UNICODE` `INPLACE_ADD_UNICODE` `EXTEND` `SUBSCR_LIST_INT` `SUBSCR_LIST_SLICE` `SUBSCR_TUPLE_INT` `SUBSCR_STR_INT` `SUBSCR_DICT` | `SUBSCR_GETITEM` (1) |
| `COMPARE_OP` | `INT` `FLOAT` `STR` | |
| `TO_BOOL` | `BOOL` `INT` `NONE` `LIST` `STR` `ALWAYS_TRUE` | |
| `CONTAINS_OP` | `DICT` `SET` | |
| `STORE_SUBSCR` | `LIST_INT` `DICT` | |
| `UNPACK_SEQUENCE` | `TWO_TUPLE` `TUPLE` `LIST` | |
| `CALL` | `BUILTIN_O` `BUILTIN_FAST` `BUILTIN_FAST_WITH_KEYWORDS` `BUILTIN_CLASS` `METHOD_DESCRIPTOR_O` `METHOD_DESCRIPTOR_NOARGS` `METHOD_DESCRIPTOR_FAST` `METHOD_DESCRIPTOR_FAST_WITH_KEYWORDS` `LEN` `ISINSTANCE` `LIST_APPEND` `TYPE_1` `STR_1` `TUPLE_1` `NON_PY_GENERAL` | `PY_EXACT_ARGS` `PY_GENERAL` `BOUND_METHOD_EXACT_ARGS` `BOUND_METHOD_GENERAL` `ALLOC_AND_ENTER_INIT` (1) |
| `CALL_KW` | `NON_PY` | `PY` `BOUND_METHOD` (1) |
| `FOR_ITER`, `SEND` | | (3) |

1. The forms that push a Python frame inside ceval. CPython's specializer refuses them while any eval-frame hook is
   installed, so the bytecode of a process running paal never has them. What they would do is the runtime's direct
   call (docs/42), from the unspecialized instruction.
2. A locked store into a dict's entry: a C helper like the two the other stores use, which nothing here needed
   enough to add.
3. Not sites: they are control flow, which is the baseline lowering's, and it has list, tuple and range loops
   inline already. (`FOR_ITER_GEN` and `SEND_GEN` are not used by the free-threaded build at all.)

`python -m paal.rote.census MODULE...` runs CPython test modules under the engine and says how many of the sites it
compiled got a fast path, and which forms it met that have none - the list the emitters were written from, most
common first.

An emitter is a transcription, and nothing can check a transcription but a reader. What can be checked is that
the text is still the one that was read: each emitter's micro-op has the digest of its definition pinned
(`paal/rote/_pins.py`), and a test holds them together. On a CPython bump the test names every micro-op whose
definition moved; each is read against its emitter again, and only then re-pinned (`python -m paal.rote.pins`).

Where an emitter is *not* the definition to the letter, it says so where it stands. The kinds:

- **A guard CPython does not make.** A dict's keys are read without its lock only if the dict is marked shared (or
  is the reading thread's own): a copy of the globals has the same keys version and no mark, and its replaced keys
  are freed at once. The built-in engine's global cache guards the same (`_lower_global_cache`).
- **A lock the IR cannot take.** The stores into instances, slots and lists go through the runtime's helpers, which
  lock, make the instruction's guards under the lock, and store; `CALL_LIST_APPEND` is `PyList_Append`. A list item
  is read on `_PyList_GetItemRef`'s lock-free path only - where that would take the lock, the form misses.
- **A reference kept a little longer.** ceval moves a value out of the frame and drops its stack before anything
  can run; a fast path that calls a helper with the stack still showing the value lends it instead, and closes its
  own reference after (see the next section for what happens otherwise).
- **An instruction ceval skips.** `CALL_LIST_APPEND` and `BINARY_OP_INPLACE_ADD_UNICODE` are picked by the
  specializer only before a `POP_TOP` / `STORE_FAST` they then skip. Unrolled, the next instruction is lowered
  where it stands, so the form leaves on the stack what that instruction takes.
- **The calls CPython names, when the runtime has a better one.** `CALL_NON_PY_GENERAL`'s body is the general
  vectorcall; the runtime's call first tries what it can reach directly, and transcribed to the letter the
  specialized form was the slower way to make those calls.

## What it found on the way

**Three families that are not.** The definitions call `LOAD_CONST`, `RESUME` and `JUMP_BACKWARD` families too - they
rewrite themselves once - but they have no counter. The first scaffold took the code unit after a not-yet-run
`LOAD_CONST` for one and counted it down: the next instruction's opcode. Every single-threaded test passed, because
the interpreter has always run a `LOAD_CONST` before the function is compiled; the built-in engine's threaded fuzz,
run under this engine (`pytest paal/tests --engine rote`), died in its first seconds - a new thread's copy of the
bytecode has run nothing. A family is now one whose head begins with a `_SPECIALIZE_*` micro-op, which the
definitions say.

**A store that let go too early - in the built-in engine.** Writing `STORE_ATTR_INSTANCE_VALUE`'s emitter against
the runtime's store helper raised a question the helper's first user had answered wrongly. ceval moves the value
into the object, drops its stack below both inputs, and only then releases the old value - which can run a
`__del__`. The built-in engine's cached store (docs/43) handed the helper the frame's own reference and released
the old value with the frame still showing both slots, on the reasoning that the object now held the value. It
does - until that `__del__` stores to the attribute again. Then the value is freed under a frame slot that still
shows it, and the free-threaded collector's mark-alive pass reads every slot of every running frame (docs/42): a
collection inside that `__del__` is a use-after-free. Both engines now lend the value - the helper takes a
reference of its own, and the frame's is closed after - at the price of one reference count up and down per store.
`paal/tests/test_close_discipline.py` has the case.

**... which its test could not have seen.** That test ran each case at the baseline tier and then at the optimizing
one - on the same function. Compiled code outlives an install session, so the second run found the first's code and
ran that: the optimizing tier was never what was tested, for any case. Each test now has a code object of its own
and drives it to the tier it names; the three older cases pass there too.

**Functions that are simply long.** A black-box test of the built-in engine failed under this one with nothing
but `internal_error`: a loop with seventy assignments in it would not compile. Neither, it turned out, would a
hundred lines of straight-line code under the built-in engine. pyqbe's walks of the control-flow graph -
postorder, loop marking, SSA renaming down the dominator tree - were qbe's recursions, as deep as the function's
longest path is long; and a compile runs on a thread of the program, under the program's recursion limit. The
function stayed interpreted, without a word. (A compile worker is a process of its own, with a limit of its own;
those compiled. And pyqbe's own tests raise the limit for the whole test run, so the suite run whole never saw
it.) This engine's sites are a dozen blocks in a row each, so it met the limit at a fraction of the length. The
three walks are loops now, visiting the same blocks in the same order - the back end's golden outputs are
unchanged, and its speed (`bench_pyqbe`) - and `paal/tests/test_long_functions.py` compiles a hundred-line loop
at the limit CPython starts with, under whichever engine it is run with.

**A `gc.collect()` that collects nothing.** Soaked under this engine on a busy machine, `test_list`'s
`test_free_after_iterating` and `test_descr`'s `test_cycle_through_dict` each failed about once in eight runs of
their modules: a cycle made a moment before `support.gc_collect()` was still alive after it, in the later rounds
only. No reference was leaked and no frame showed the objects. CPython's `gc.collect()` starts nothing while a
collection is in progress on another thread - it returns 0 at once - and the compile thread, allocating as it
compiles, is collected on like any other: on its thread, for as long as the heap is large. Three collections
asked for, 3 microseconds, none run. Ten lines show it with no JIT at all
(`paal/tests/test_soak_collect.py`), and it is as true of the built-in engine, whose compiles in worker processes
only make it rarer. It is in CAVEATS.md; and the soak tool's children now get the collection they ask for - a
call that started none of its own waits for the one in progress and asks again - so that what the differential
test tests is the JIT.

## Numbers

**Every number in this section was taken on an interpreter built with plain `./configure` - `-O3`, no profile, no
LTO - which is not what anyone runs. Against CPython built `--enable-optimizations --with-lto` the timings below
come to 1.13x, not 0.91x, and the instruction counts are a little worse too: docs/68 has both tables again, and
what that changes in the reading of them. What follows is as it was written.**

How many instructions a call of each workload executes, the interpreter against this engine
(`python -m paal.rote.steps glue glue2 game`: one call single-stepped, in a process of its own; exact, whatever
else the machine is doing), and of the engine's, how many are in generated code, in libpython, and in paal's
runtime:

```
workload               ceval        rote  rote/ceval    generated  libpython    runtime
----------------------------------------------------------------------------------------
attr_sum              119020      143472       1.21x        92353      42852        605
method_sum            179288      226187       1.26x       113529      41736      64087
filter_map            161519      219494       1.36x       126886      22112      64146
slots_dot             305477      374259       1.23x       176592     107663      68723
bimorphic             233672      265588       1.14x       114387      77030      64205
dict_get              161893      159267       0.98x        98793      53515        572
call_chain            357463      454335       1.27x       168919      80664     191313
make_objects          412953      426394       1.03x       108726     167637     117619
kw_calls              222874      254261       1.14x        88481      56202      93795
fstrings              504462      540098       1.07x       155572     327261      17246
dict_items             84696       98001       1.16x        35286      52843       1814
type_checks           230769      266896       1.16x       180091      76519        513
abc_checks           1909956     1905163       1.00x       303324    1312592      84834
gen_pipeline          460584      604449       1.31x       252772     156584     172304
await_chain          1918238     2285774       1.19x       482026    1113284     545049
try_except            359605      400455       1.11x       121315     229193      12195
str_methods           346926      345526       1.00x       147124     181008        641
attr_update           113166      134351       1.19x        75663      37137      12246
----------------------------------------------------------------------------------------
geometric mean                                 1.15x
```

```
workload               ceval        rote  rote/ceval    generated  libpython    runtime
----------------------------------------------------------------------------------------
nbody               39872496    42019280       1.05x     19729981   14821172    2853809
fannkuch            82391025    80185186       0.97x     28564209   44097776    2120985
spectral_norm       68129802    78609795       1.15x     31478282   32146236    8990613
binary_trees        32286186    37402526       1.16x     14437452    4020643   18325870
fasta               13108910    15019252       1.15x      5171373    7117963    1192677
mandelbrot          39035104    39476454       1.01x     15187518   18850881     276149
ray_dc              27396449    22018315       0.80x      7114776    8469864    4643296
ray_nt              30279414    32963641       1.09x      6176382   19222836    4855469
records             11609619     9023262       0.78x      2712213    3222607    2577052
scheduler           10030224    10740171       1.07x      4556621    2732880    3017660
----------------------------------------------------------------------------------------
geometric mean                                 1.01x
```

(The second table was counted one form earlier than the first - before `LOAD_SUPER_ATTR_METHOD`, which of these
only `scheduler` has a site for; the suite takes most of an hour to step.)

So: the interpreter's own count on the programs, and some 15% over it on the glue. Two things are between this
and "ceval without the dispatch", and neither is this engine's:

- **A Python function calling another.** `call_chain` is three small calls per item, 600 a call of the workload:
  42% of its instructions are in paal's runtime - 318 per call, in the three functions that push the callee's
  frame, find its code and enter it, and clear the frame afterwards (`python -m paal.rote.steps glue call_chain
  --where` names them). ceval makes that call without leaving its loop. Every workload whose runtime column is
  large is paying this (`method_sum`, `gen_pipeline`, `await_chain`, `kw_calls`).
- **The back end.** `attr_sum` makes no Python call: eleven bytecode instructions an item, 200 items. The
  interpreter spends 595 machine instructions an item on them, all told; this engine 462 in generated code and
  214 more in libpython - the integer arithmetic, which the interpreter's 595 include. So the generated code runs
  some 460 instructions where ceval's loop runs under 400 for the same eleven: it has no dispatch and no decoding,
  and what it has instead is register traffic. Half of the instructions pyqbe emits for that function - 984 of
  1,895 - are register-to-register moves, reloads, spills and exchanges
  (`PAAL_DIAG=dump=asm python -m paal.rote.bench glue attr_sum` prints the assembly): it allocates registers a
  block at a time and repairs the edges between them, and every instruction here has a cold path with a call in
  it.

Instructions are not time: an unrolled function has no indirect jump to mispredict between its instructions. Timed
(`python -m paal.rote.bench --jobs 6 glue glue2 game`, each workload in a process of its own, the machine otherwise
idle; nanoseconds a call):

```
workload             ceval ns      rote ns  rote/ceval  compiles
----------------------------------------------------------------
attr_sum                 9427         7927       0.84x         1
method_sum              14649        14557       0.99x         2
filter_map              11595        15060       1.30x         2
slots_dot               28799        27619       0.96x         2
bimorphic               21478        20077       0.93x         3
dict_get                14585         9718       0.67x         1
call_chain              31544        30158       0.96x         4
make_objects            36203        37130       1.03x         2
kw_calls                19071        18448       0.97x         2
fstrings                56997        55201       0.97x         1
dict_items               7798         7341       0.94x         1
type_checks             21840        22419       1.03x         1
abc_checks             234965       204588       0.87x         3
gen_pipeline            38705        46679       1.21x         5
await_chain            249061       257837       1.04x         4
try_except              48609        45297       0.93x         1
str_methods             36681        29704       0.81x         1
attr_update             11317        10228       0.90x         1
nbody                 4770560      3773455       0.79x         6
fannkuch              9725207      8670054       0.89x         1
spectral_norm         7704331      7204939       0.94x         6
binary_trees          2698264      2296727       0.85x         3
fasta                 1467637      1521540       1.04x         7
mandelbrot            4404861      3199351       0.73x         2
ray_dc                3371456      2182056       0.65x        12
ray_nt                4090049      3806654       0.93x        12
records               1407487       883903       0.63x         7
scheduler             1072306      1013615       0.95x        13
----------------------------------------------------------------
geometric mean                                   0.91x
```

(0.91x again on a second run. With other work on the machine the same command gave anything from 1.0x to 1.4x,
single workloads moving by a quarter between runs - which is what the instruction counts are for.) The built-in
engine is several times faster than the interpreter on these suites (`python -m paal.tools.bench`): betting pays.
This is what not betting comes to - the interpreter's speed, a little better. (Against a release build: a little
worse, and on code that is mostly calls a good deal worse - docs/68.)

What it costs to have (`python -m paal.rote.census --bench glue glue2 game`): the three suites' 249 functions have
2,875 sites, 65% of them with a fast path; they are 3.1 MB of machine code - 1,070 bytes a site - and took 60
seconds of a compile thread to make, 21 ms a site.

And under threads, `python -m paal.rote.scaling` above.

## Tests

- **Each form** (`paal/rote/tests/test_*_forms.py`, `rote.testing.check`): the same results and the same exceptions
  as the interpreter on the same arguments, on the fast path and off it - each guard made to fail in turn, by an
  operand that is nearly right; the fast path shown to be what ran (the site's counter does not move); reference
  counts unchanged over many calls, with the operands owned by the stack (an operand read from a local is borrowed,
  and a missing close of one cannot be seen). The emitters were then broken on purpose, by hand - a guard, a close,
  an increment removed, one at a time - and the tests extended until they caught each break that a result can
  show; what is left uncaught is a handful of guards whose absence none does (a bounds check on an index the cache
  gave, the `valid` byte of inline values that are valid). That was a scratch run: there is no mutation tool in
  the tree.
- **Under threads** (`test_data_threads.py`, the thread cases of the attribute tests): readers on containers and
  objects another thread rewrites.
- **The engine's life with a function** (`test_lifecycle.py`): compiled cold, the exits, the recompile; a change of
  types followed and what it had kept; two types alternating; exits rationed; a settled function neither looked at
  nor counted; forms taken from every thread's copy of the bytecode.
- **Both architectures** (`test_cross_arch.py`): every suite's functions generated for amd64 and for arm64. Only the
  native one runs.
- **The built-in engine's black-box tests, under this engine**: `pytest paal/tests --engine rote`. Every `install()`
  of the run that names no engine installs this one, and a test that waits for the optimizing tier waits for this
  engine's code. 308 of the suite's 597 tests run, and pass - the programs of the bench suites against the
  interpreter, the close discipline, the threaded fuzz among them. The other 289 are about the built-in engine's
  own workings (its tiers, plans, feedback, counters, IL) and are listed in
  `paal/rote/tests/builtin_suite_skips.txt`: each failed, was looked at, and fails on an assertion about those -
  none on what a program computed.
- **The differential fuzz**: `PAAL_FUZZ_SEEDS=40 pytest paal/tests/test_fuzz_glue.py --engine rote` - 86 passed.
- **CPython's own tests** (`python -m paal.tools.soak --engine rote`): the quick set, 24 modules, the same as
  plain; `--full`, 109 modules at threshold 1 - everything that runs compiled cold, then recompiled as the
  interpreter specializes it - 0 differing, in 37 minutes. (One known difference in each, as under the built-in
  engine: `test_descr.test_slots`, which counts objects while the compile thread allocates.)

## Not done

- **Python calling Python** - the first of the two above, and the larger. It is the shared runtime's path, so both
  engines have it; the built-in one mostly inlines its way out.
- **What the code weighs.** A kilobyte of machine code a site, and tens of milliseconds to make it: the fast path
  is small, and behind it are the unspecialized instruction, its error path and the way out to the interpreter,
  each emitted where it stands. The rationing and the asking went into two shared stubs, and reference counts on
  cold paths became calls; the unspecialized forms could be shared the same way.
- **No way back in.** An exit costs the rest of the call. A loop that runs for the life of the process in one call
  and exits once stays in the interpreter.
- **The stack pointer is stored after every instruction** - the baseline lowering's way, which is what makes every
  instruction boundary a place to leave from. ceval keeps it in a register between the calls that need it.
- **One form** the hook leaves possible: `STORE_ATTR_WITH_HINT` (above).
- **Seen, and left**: under `sys.settrace`, CPython's `test_sys_settrace.test_20_async_for_loop` gets one
  `exception` event more than it expects per iteration - under the built-in engine as under this one (the module
  is in neither soak set). And a signal that arrives during a call is handled at the next back-edge, not after the
  call as ceval's `_CHECK_PERIODIC` has it, unless the call was made by one of this engine's specialized forms
  (CAVEATS.md has the back-edge).
- **The scaffold's rough edges**, as the emitters found them: `Site.sync()` commits, so an emitter whose helper
  guards and acts in one call sets the frame in order by hand; an emitter cannot see the next instruction
  (`BINARY_OP_INPLACE_ADD_UNICODE` reads the following `STORE_FAST`'s local at run time, which it knows at compile
  time), nor pass a value to a later micro-op of its form but by reading the cache again.
- **arm64 and macOS**: generated for arm64 in the tests, never run there. The C changed (`make build`).
