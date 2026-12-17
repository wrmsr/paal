# 50 — isinstance and len inline, the diagnostics switches, and the real program

A four-hour stretch aimed at the real program, in this order:

1. the refcount question doc 49 left open - decided, and the tier-ups-first queue landed;
2. the diagnostics switches in one place, with the attribute-miss counter you asked for;
3. `isinstance` and `len` specialized as CPython does, plus an inline negative for `isinstance`;
4. two code-generation bugs the work surfaced, in pyqbe and pyasm;
5. what the real program looks like after all that, and what `check.` needs.

## The refcount question, and the queue

Doc 49 held back the tier-ups-first compile queue because one refcount test failed with it: the class `Sq` gained
three references per run. The cause is bounded retention, not a leak, and it is deliberate: a re-attach (tier-up,
re-tier) moves the replaced compile's code and metadata to the code state's retirement lists, freed with the code
object, because another thread may still be running the old code and there is no safe point to free it. Each new
compile's metadata pins the classes its caches reference, so a recompile landing inside the test's window showed as
drift. With tier-ups first, the bounded re-tier (doc 33) landed inside the window; with FIFO it had landed before.

The test now lets the re-tiers settle before its window, CAVEATS.md says what is retained and why, and
`get_code_state(fn)['retired']` counts a function's retired compiles. The queue change is in: on the HTTP server it
takes the functions at the optimizing tier from 0 to 67 in a minute, and a request from 818 to 735 µs.

If you would rather replaced compiles were freed earlier: that needs a proof no frame is in them - a QSBR-style
quiescence over all threads' native entries, or a generation count on frames entering native code. It is bounded
either way (a handful of compiles per function), so I left it.

## The diagnostics switches

`paal/diag.py` is now the one module that reads the environment, into one frozen record:

    PAAL_DIAG='{"dump": "il,asm", "comments": true, "attr_misses": true}'   a JSON object
    PAAL_DIAG='comments,attr_misses,dump=asm'                               or a comma list

`PAAL_DUMP` and `PAAL_COMMENTS` still work and are folded in there. The record is re-read when asked (per compile,
per install) - the test suite flips switches per test; that is the one mutability kept. It is not the configuration
object you want; it is its shape, behind one variable, so the names stop being strewn through the code.

**The attribute-miss counter** (`attr_misses`) counts, per (code, offset), the LOAD_ATTR sites that take the generic
path. It counts in the C fallback that the compiled code calls either way, so turning it on changes no generated
code. `paal.diag.attr_misses()` reports each site with its name, line, count, and whether the site had an inline
cache that missed (an instance whose inline values were detached into a real dict, say) or was never cached (the
baseline tier; a shape nothing specializes). Inside a carried loop a cache miss deopts to the interpreter instead of
calling the fallback, so `bench_real picture` prints each function's deopts beside its tier, and the top miss sites.

On the way, what detaches an instance's inline values in 3.14: assigning `obj.__dict__`, or the shared keys
overflowing. Adding a new attribute, even through a materialized `__dict__`, grows the shared keys and stays inline;
deleting one leaves an empty inline slot. My "dict-backed" in doc 49 meant only the detached case.

## isinstance and len

CALL-site feedback now records a builtin function's identity (read back only against the builtins the reader knows,
by address: `isinstance`, `len`), and a site whose callee was always one of them with its arity is lowered as
CPython's CALL_ISINSTANCE / CALL_LEN: the callable guarded by identity, no self, then the builtin's work.

`isinstance(inst, cls)`, as `PyObject_IsInstance` decides it:

- the exact type: true, whatever `cls` is;
- a plain class (its metaclass exactly `type`, so no `__instancecheck__`) that `PyType_IsSubtype` - an mro scan in
  C, no Python - finds a base of the instance's type: true;
- a plain class that is not: **false, inline, when the instance's type is one whose `__class__` is object's own.**
  `PyObject_IsInstance` says no to a plain class only after looking up `inst.__class__`, which a type may override;
  for a type whose `__class__` resolves to object's descriptor and whose attribute lookup is the generic one, the mro
  scan's answer is final. Such types are remembered by (type, version) in a direct-mapped table the generated code
  reads inline; the full check fills it after saying no. A hit needs both words to match, and a type's version is
  unique to one state of it, so a torn or stale pair can only miss; a `__getattribute__` or `__class__` added later
  changes the version.
- anything else - a tuple of types, an ABC or other metaclass, an unremembered type's negative, errors - is the full
  `PyObject_IsInstance`, through a helper that also fills the table.

`len(x)` reads the size field of an exact list, tuple, str, dict, bytes or bytearray and asks `PyObject_Size` for
anything else (a `__len__` in Python, errors). Both close the call window and push the result as the call would; the
C paths may run Python, so the frame is synced before them, and the post-call monitoring check stays.

`test_builtin_calls.py` checks both against the interpreter across the shapes above (a `__class__` property that
lies, a metaclass `__instancecheck__`, ABCs, tuples, bad arguments, `__len__` returning a negative, a huge or a
non-int, no `__len__`, a rebound `isinstance`/`len`, a finalizer run by closing the argument), that references stay
balanced, and that a remembered negative is re-decided when the class changes.

`type_checks` - the glue microbenchmark of `isinstance` and `len`, the one that was slower than the interpreter -
went from 1.17× to **0.73×**: 1.10× with the positives inline, 0.73× once negatives were too (two thirds of its
checks are negatives, as `if not isinstance(msg, X): return` is in your code).

## Two code-generation bugs

The inline negative reads a table at a 64-bit absolute address plus a register offset: `load(add(BIG, %reg))`. That
crashed at first, inside paal's own `_as_code` (compiled at threshold 1, it has an `isinstance`):

- **pyqbe folded the 64-bit constant into the addressing mode** and emitted `BIG(%reg)`. qbe itself does the same
  (its `refn` has no range check) and its output would be rejected by the assembler; a deliberate departure now
  refuses to fold a displacement outside 32 bits (`_add_disp` in amd64 isel), leaving the addition an instruction
  with its constant loaded into a register. The differential suite is unaffected (no corpus case has one), and a unit
  test pins the behavior.
- **pyasm truncated the displacement to its low 32 bits, silently.** It raises now. That is the fix that matters:
  the same mistake anywhere else becomes a failed compile, not wrong code.

## The real program

`python -m paal.tools.bench_real picture`, with `PAAL_DIAG=attr_misses`, after the above:

- the twenty hottest functions: thirteen optimized, three at baseline, four C or not compiled - about as before;
- **LOAD_ATTR: 31 million misses at 262 sites in a minute, and every one of them "uncached"** - sites paal never
  specialized at all, not caches that missed. The top of the list, from one function (`_inbound`, optimized) and its
  neighbours:

      3053585  uncached  IoPipelineHandlerContext._pipeline (core.py:480) .not_none
      1358336  uncached  _IoPipelinePropagation._p (core.py:1078) .not_none
       723747  uncached  IoPipelineHandlerRef.__init__ (core.py:377) ._pipeline
       698664  uncached  IoPipelineHandlerContext._inbound (core.py:615) .state
       698664  uncached  IoPipelineHandlerContext._inbound (core.py:616) ._state
       698664  uncached  IoPipelineHandlerContext._inbound (core.py:616) .State
       698664  uncached  IoPipelineHandlerContext._inbound (core.py:616) .READY
       698664  uncached  IoPipelineHandlerContext._inbound (core.py:619) ._FORBIDDEN_INBOUND_TYPES
       698664  uncached  IoPipelineHandlerContext._inbound (core.py:625) .MustPropagate

  Three forms, none of which paal caches today:

  1. **a method read in the plain attribute form.** In your code `check` is the `Checks()` *instance* (`from
     ...lite.check import check`), and CPython's compiler never emits the method form for a name bound by an import:
     `check.not_none(x)` is a plain `LOAD_ATTR not_none`, a `PUSH_NULL`, and a CALL of the bound method the read
     allocated. CPython does not specialize that read either (its method caches want the method form). The single
     largest item - three sites, 5.7M misses a minute;
  2. **class attributes read through an instance** - `self.State`, `self.READY`, `self.MustPropagate`,
     `self._FORBIDDEN_INBOUND_TYPES`: nested classes, enum members, constants (CPython's
     LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES / _NO_DICT, and LOAD_ATTR_CLASS on the class itself);
  3. **properties** - `self.state` is one (LOAD_ATTR_PROPERTY: the getter is an inlinable body);

  and `self._state`, `self._pipeline` in an optimized function missing every time wants a look too: either a
  polymorphic receiver at the site (several context classes) or a shape the planner refuses.

So doc 49's guess at the order was wrong in one place: LOAD_ATTR's *remaining* forms are not a tail, they are where
this program's attribute reads go. The counter was worth building before the next round of specializations; it is
the measurement to steer that round by.

## check.

Your code leans on `check.not_none(x)`, `check.isinstance(x, T)`, `check.state(...)` - 108 `not_none` calls per HTTP
request - and paal's `utils/check.py` is a copy of that module. What a call to it is at runtime:

- `check.not_none` is not the module-level function in the source. At import the module rebinds each proxy function
  to the **bound method** of its module-global `Checks()` instance (to drop one layer of call). So `check.not_none(x)`
  is `LOAD_GLOBAL check` (a module), `LOAD_ATTR not_none` (a module attribute, in method form), `CALL 1` with the
  callable a bound method and a NULL self - and the method has a defaulted `msg` the call leaves out.
- the method's body is three instructions on its hot path and a cold branch:

      LOAD_FAST_BORROW v
      POP_JUMP_IF_NOT_NONE L1
      NOT_TAKEN
      <self._raise(ValueError, 'Must not be None', msg, Checks._ArgsKwargs(v), render_fmt='%s')>
      L1: LOAD_FAST_BORROW v
      RETURN_VALUE

  `check.isinstance` is the same shape around an `isinstance` call; `check.state` around a `TO_BOOL`.

Three extensions to the inliner (docs 29, 43, 44) cover it:

1. **Bodies with a cold path.** The inliner took single-block, straight-line bodies: a spliced body cannot raise or
   call out. A body may now branch: its blocks are *hot* - every op admitted (`IS_OP`, `POP_JUMP_IF_*`, `NOT_TAKEN`,
   `LOAD_CONST` of the callee's own constants join the list), ending in a return or a *forward* branch, so the hot
   blocks form a DAG - or *cold*, anything else. A cold block lowers to the inline deopt that already existed, at its
   entry: nothing of it runs speculatively; the interpreter re-runs the call and raises as the body would, with the
   callee's frame in the traceback. The lowering splices each hot block as its own MIR block with mapped labels, the
   body's operand stack in its scratch frame between blocks, and the returns meeting at one join through an extra
   scratch word (MIR has no phi). A straight body is spliced as before, a nested one's raw number still forwarded.
2. **Bound-method callees.** CALL feedback records a bound method as its function's code with a marker bit; the plan
   guards `type(callable) is method`, the method's `__func__` a function of the planned code, a NULL self; the body's
   first local is the method's `__self__`, owned, and the arguments follow (CPython's CALL_BOUND_METHOD_EXACT_ARGS).
3. **Defaults.** A call leaving trailing parameters to the function's defaults is planned with that count; the guard
   reads the function's `__defaults__` at runtime and checks its length, and the body's last locals come from its last
   items (CALL_PY_WITH_DEFAULTS). Nothing about the defaults is baked, so a rebound `__defaults__` is simply seen.

"Cold" is a bet. `check.not_none`'s cold path is not a `raise` statement but a call to `self._raise(...)` that falls
through to the return - the shape cannot be told from a raise statically, so a cold block is any block not admitted.
A wrong bet (the branch is the common one) is a deopt on every call. The first version of this made ray_dc's `work`
deopt thousands of times. So the bet is checked at runtime, as CPython checks its own: **a deopt storm** - 64 deopts
of one optimized compile - asks for a recompile, which the runtime makes with cold-path bodies refused for that code,
once; a storm from anything else costs nothing further. The deopt counter already existed; the extension asks for the
recompile, and `cold_paths` in the metadata says which way a compile went.

The other thing that had to change was timing. With tier-ups served first (doc 49), a caller's optimizing compile
usually comes before its callees' *first* compiles - at threshold 1, those wait behind hundreds of library functions
touched once - so the plan never formed, and the one bounded re-tier 64 calls later usually found the same. Now an
optimizing compile reports the recorded addresses of callees it could not resolve, and **when a code object at such
an address compiles, the runtime queues the waiting caller for an optimizing recompile** (`request_tier_up`, ahead of
first compiles). Event-driven, no guessing at call counts, and nothing is dereferenced: an address reused by another
code wakes the caller for one recompile that finds no plan.

The wait reaches through the bodies: `call_chain`'s `work` inlines `top`, which inlines `mid`, which inlines `leaf`,
and the recompile that `top`'s compile wakes finds `mid` not compiled yet - without the deeper waits the plan was
dropped and nothing re-armed, and call_chain read 0.97× instead of 0.43×. So the callees an inlined body's own
feedback cannot resolve are waited on too, and the count-based re-tier (for a callee compiled but not yet run enough
to have recorded feedback) may fire three times rather than once.

And tier-ups first is now bounded: after three tier-ups in a row with a first compile waiting, the first compile goes.
Under the test suite's load the recompiles the wake-ups add had pushed a first compile past a timeout; a program's
hot path still recompiles promptly, and nothing starves behind it.

With these, `check.not_none(x)` is a method-type check, an identity compare of `__func__`'s code, a NULL test on `x`,
and the value - no frame, no call. `test_inline_cold.py` checks guard-and-raise bodies, two-return bodies, a
specialized compare guarding the cold path, a body with a loop (refused), a bound method whose instance is swapped
(the body's self follows it) and then replaced by a plain function (the ordinary call), `check.not_none` with and
without its message, tracebacks equal to the interpreter's, balanced references across the raise paths, and a cold
path that is in fact hot: dropped after its storm, the deopts stop, the results stay right.

## The benchmark harness measured too early

With tier-ups first, `work` being optimized and the JIT idle no longer means its callees are: their tier-ups need
their own native calls *after* their first compiles, which now come later. nbody's "optimized" time was its
baseline time - the whole-program suite read 1.6× for it, and 4× for scheduler - until the harness learned to settle
until a whole pass compiles nothing (`JitRuntime.compiles`). The code was never slower; the refcount tests settle
the same way now. The re-measured suite, on this stretch's code, machine idle:

| game          | doc 48 | now   |
|---------------|--------|-------|
| nbody         | 0.38×  | 0.37× |
| fannkuch      | 0.89×  | 0.89× |
| spectral_norm | 0.61×  | (0.38×: the interpreter column was disturbed; unchanged code) |
| binary_trees  | 1.00×  | (0.65×: likewise) |
| fasta         | 1.03×  | 1.02× |
| mandelbrot    | 0.07×  | 0.07× |
| ray_dc        | 0.43×  | 0.44× |
| ray_nt        | 0.33×  | 0.34× |
| records       | 0.85×  | 0.91× |
| scheduler     | 1.12×  | 1.13× |

and `type_checks` 1.17× → 0.73×, the glue suite otherwise within noise. One thing seen on the way: ray_dc's `work`
reports about 16 deopts per call in the steady state (`get_code_state`), at the same speed as before - whatever
deopts there is cheap, but it should be found.

## Next

- **LOAD_ATTR's three forms** from the miss counter, in the order of the counts: module attributes in method form
  (`check.not_none` - the single largest item, and the inlined call now sits behind it), class attributes read
  through instances and on classes (nested classes, enum members, constants), properties (the getter is an inlinable
  body now that bodies may branch). Then find out why `self._state` in an optimized `_inbound` misses every time.
- **`check.isinstance(x, T)`** is a body around an `isinstance` call: a nested builtin call inside an inlined body,
  which the body planner does not admit yet (it admits nested *inlined* calls). `check.state(...)` is a `TO_BOOL`
  then a cold raise: admitted, if its receiver reads cache.
- **The baseline tail.** A third of the hot functions still sit at baseline after a minute; the compile itself is the
  limit (doc 49). The hottest-first order helps the ones that matter most; the rest is compile speed.
- **isinstance's result** is boxed to a bool and re-tested by `TO_BOOL`; feeding the flag to the branch directly, in
  register mode, would take the remaining allocation and compare out of `if isinstance(...)`.

## The ten reads of `_inbound`

One hot method, `IoPipelineHandlerContext._inbound`, has ten LOAD_ATTR sites on the generic path, each taken once
per request; they are a fair sample of what the real program still pays for:

- `check.state` twice: the plain-form method read (form 1 above).
- `self._invalidated` and `self._FORBIDDEN_INBOUND_TYPES`: class attributes read through the instance, never set on
  it. CPython's LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES: the method cache's guards exactly (type version, inline values
  valid, shared keys without the name), pushing the class attribute instead of (func, self). The planner refuses
  these today because a class attribute of that name exists (`plan_instance_attr`).
- `self._pipeline` and `pipeline.state`: properties (the getters are inlinable bodies now).
- `pipeline._state` and `pipeline._execution_depth`: instance values *with a class default of the same name*
  (`_state: State = State.NEW`). Refused by the same check; CPython treats the shape as INSTANCE_VALUE when the class
  attribute is not a descriptor (the instance value wins when set; the slot being NULL is the miss that reads the
  default). One condition in `plan_instance_attr`.
- `IoPipeline.State`, `.READY`, `IoPipelineMessages.MustPropagate`: attributes of a *class* receiver -
  LOAD_ATTR_CLASS, guarding the class's version tag. The type feedback records only the metaclass; the class itself
  comes from the LOAD_GLOBAL cell in front of it.

## The compile churn the real program showed

Running the HTTP server for seven minutes with the compile count printed every ten seconds: 150 compiles in the
first hundred seconds, then 60 to 90 *per ten seconds* for a minute, with the per-request time climbing from 571 µs
to 726 µs as it went - the compile thread's allocation drives the collector, which stops every thread. Functions
had been recompiled eight and nine times each (`retired` in their code state), every one of them with
`unresolved_callees` set and `inline_pending` on.

Two causes, both from this chunk. A CALL whose callee is a builtin the planner has nothing for - `time.monotonic`,
`getattr`, a module's C function - was recorded by its address, which the reader could not resolve to a code, a class
or a known builtin, so it reported it as "a function not compiled yet": nearly every real function was waiting on
addresses no compile would ever land at, and re-arming its count-based re-tier three times for nothing. Builtin
callees now carry their own tag bit (`BUILTIN_BIT`), and an unknown one reads as "a builtin, not one we plan". And a
tier-up could be requested from three places - the call count, a callee landing, a deopt storm - with nothing
checking whether one already waited: a function with ten callees landing in a burst was queued ten times. A code
state now remembers that a tier-up request is in the queue and later requests are no-ops until the compile thread
takes it (the recompile it gets sees everything that landed meanwhile).

With both: 198 compiles by 150 seconds where there had been 432, the most-recompiled function at five compiles
where there had been nine, and the waiting list made of functions that will compile (45 entries, growing as callers
reach the optimizing tier) rather than C functions (64 that never would). The per-request time two minutes in: 570
µs, where the churning run read 694 - and the interpreter 489. The queue is still not idle at that point: the real
program's compiles take minutes in all, which is the next thing to look at in the harness - compile time itself (the
settle rule from doc 48 applies to it as much as to the suites).

## A hang in the poll loop (open - found and fixed in doc 51)

Running the HTTP server longer than the surveys ever had - the churn measurement ran minutes, not sixty seconds -
every JIT run stopped making progress between 140 and 185 seconds in. Not a crash and not a deadlock: the main
thread at 100% CPU, the compile thread asleep in its wait, memory steady. `faulthandler` on SIGABRT places the main
thread in the sync driver's `_wait_for_io` (omcore `io/pipelines/drivers/sync/core.py` line 557, the `for fd, ev in
events.items()` loop that registers descriptors with the poller), under `_wait_for_io_or_timer` ← `next` ←
`loop_until_done`; the C stack's top frame is in no library - native code. The interpreter runs the same loop for
200 seconds and more (439,710 requests, memory flat at 54 MB; under the JIT 90-100 MB, fluctuating with compiles,
not climbing).

So a compile of `_wait_for_io`, or of something spliced into it, loops forever once it runs natively. Those poll-loop
functions are called once per poll rather than once per request, so they reach their tier-up late, and behind a long
queue later still - which is why sixty-second surveys never met it. Whether the compile is this chunk's (an inlined
body with a cold path; builtin calls) or older (deferred float locals, loop carry; `timeout` is a float) is not
known yet. The watchdog reproduction's report of the four functions' compiled metadata at the moment progress
stops:

    STUCK at 170s, requests 267330
    _wait_for_io           READY  deopts 0  optimized, cold_paths True, no inlined bodies, no builtin calls
    _wait_for_io_or_timer  READY  deopts 0  optimized, retiers 4
    next                   QUEUED           (its first compile still waiting)
    _poll                  READY  deopts 0  optimized, two isinstance calls, retiers 5

`_wait_for_io` inlines nothing and calls no planned builtin: whatever loops is in the optimizing tier's own lowering
of that body - a `for` over `dict.items()` with tuple unpacking, `dict.get`, a bitwise or of two ints, method calls on
a poll object, `select.select` behind a walrus. It should reproduce alone, with a socket pair.

It is not the inliner's: the same reproduction at `b26f5df`, before cold-path inlining, stopped at 90 seconds with
the same four functions in the same tiers - and at `60fd64e`, the commit before this chunk began, at 175 seconds.
It predates everything here: an optimizing-tier compile from the earlier docs, met only now that the real program
has been run long enough. The next chunk starts with it, before anything else.

A first attempt to reproduce it alone - the static method called on a socket pair in the three shapes the server
shows it, through the baseline and the optimizing tiers - did not spin in the minute it had; what it did show is
that the optimizing compile of this one function takes more than ten seconds on its own, which is a finding in
itself (and what made a five-second watchdog cry wolf twice). The in-situ evidence stands: a watchdog reproduction
(`hangprobe.py`: the workload with a thread that reports the four functions' metadata when requests stop counting)
reproduced it at 170 seconds on the first try. Until it is found, long runs of the real program are not to be
trusted for timing, and the numbers above are from runs that stopped short of it.

## After all of it

The HTTP server, same survey as before: 725 µs per request against the interpreter's 489 (818 before doc 49, 735
after it). `check.not_none` *is* inlined at the real sites now - `_pipeline`'s CALL carries `bound=True` and
`inlined` in its metadata, with no deopts - but it does not move the number: its 108 calls a request were a few
percent, and the plain-form attribute read in front of each one still runs the generic getattr and allocates a bound
method, the first of the three LOAD_ATTR forms above. That read is where the next stretch starts: the guards exist
(`plan_instance_method`: type version, inline values valid, shared keys without the name), and on a hit the site can
either bind the method in C without the lookup, or - when the next op is the `PUSH_NULL` and the consuming CALL - push
`(func, self)` the way the method form does and allocate nothing.

The whole-program suite with everything in (machine idle): nbody 0.36×, fannkuch 0.88×, spectral_norm 0.60×,
binary_trees 1.03×, fasta 1.05×, mandelbrot 0.07×, ray_dc 0.41×, ray_nt 0.35×, records 0.87×, scheduler 1.09× - each
at or a little better than doc 48. The glue suite's spot check: type_checks 0.74×, attr_sum 0.74×, method_sum 0.47×,
dict_get 0.76×, make_objects 0.75×, call_chain 0.37× (0.43× in doc 44).

`make check` clean. Full tree (`make test-par`): 2514 passed, 130 skipped, 8 xfailed; the glue fuzzer 40 seeds clean.
