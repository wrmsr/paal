# 63. Nothing is searched for

*2026-11-12. The compiler stopped the world to look things up: the whole heap, for a function running a code object;
every class, for the type behind a recorded pointer. Both grow with the process - and the processes this is for are
large. Both are gone: what the compiler looked for, the running code now hands it. Also here: a way to see the
pauses a running thread actually sees while a program warms up.*

## Two walks

Asked whether `gc.get_referrers` was anywhere hot, the honest answer was "only on the compile thread" - and that it
was no answer. Under free threading `gc.get_referrers` stops the world and visits every object of every heap
(`_PyGC_GetReferrers`), so "on the compile thread" means every thread waits for it. Counted over `sql_render`'s
warm-up at 66ae79b - 315 compiles, 110 seconds, a heap of 200 thousand objects and 1,800 classes:

| what                                   | walks | each    | in all  |
|----------------------------------------|------:|--------:|--------:|
| `gc.get_referrers(code)`: the heap     |   174 | 12.9 ms | 2.25 s  |
| `_rt.live_types()`: every class        | 2,922 | 0.60 ms | 1.75 s  |

(counted with a wrapper around each, in a scratch script - neither exists to wrap any more; the numbers an in-repo
command makes are below.) Four seconds of a hundred and ten with nothing running, and both terms scale: the first
with the heap, the second with the number of classes - nine walks of them per optimizing compile. A process with ten
times the classes and a hundred times the objects, which is an ordinary server, would spend more time stopped than
compiling.

## What a code object does not say

The first walk answered: *which globals and builtins do this code object's functions run in?* The optimizing tier
wants that for each `LOAD_GLOBAL`'s form (docs/54), for the pair of dicts the code is compiled for and checked
against on entry (docs/55), and - asked of a *callee's* code - for the dicts a function-call plan's spliced body
reads its globals in (docs/62). A code object does not say: a function does, and a function is one of any number
over a code object. So the compiler asked the collector who refers to the code, and picked the functions out.

The frame in the eval hook's hand says it too. Every compile request the hook makes - a code object crossing the
threshold, a tier-up, a deopt storm - is made for a frame that is running the code, and `frame->f_globals` and
`frame->f_builtins` are right there. So a request now says where it came from:

- **The queue's entries are requests** (`PaalCompileRequest`): the code, a weak reference to its frame's function,
  and the addresses of the frame's globals and builtins - taken before the runtime lock.
  `_rt.take_compile_request_with_origin()` hands them to the compile thread; `take_compile_request()` is what it
  was.
- **The hook does no more than that: two pointers read, one weak reference made.** The frame it holds is not linked
  into the thread's chain yet, and a jitted caller has moved its arguments' references into it (docs/45) - some of
  them deferred ones, which only a collection that can see the frame will count. Nothing may happen here that waits
  by letting go of the thread state. (A version in between read `__name__` out of the frame's globals at this
  point: a dict read can wait for the dict's lock.)
- **Nothing of the frame's is held.** The first version of this held the two dicts, strongly, while the request
  waited - a function may not last until its code is compiled (a closure made per call, a lambda, a generator
  expression's function), and its dicts would still be there. CPython's own tests said what that costs:
  `test_generators.test_generator_resurrect` execs a few lines into a fresh namespace, drops it, collects, and
  expects the generator in it to have been finalized by then. With a request for that code in the queue, holding the
  namespace, it was finalized whenever the compile thread got round to it. A queue can be minutes long; a namespace
  dropped must go when it is dropped.
- **So the compile thread finds the dicts again, if they are still there** (`runtime._dicts_of`): through the
  function, when it still lives; else as the namespace of the module whose dict is at the globals' address
  (`inline.dicts_by_address`: `sys.modules` indexed by each module's dict address, weakly, looked through again
  when an address is not found and modules have been imported since - a pass over a few thousand entries on the
  compile thread, for which nothing stops), the builtins' address being the ordinary builtins'. A dict cannot be
  weakly referenced; a function or a module can, and each gives its dict back. A function made per call in a real
  module is compiled for its dicts every time - under the walk it was only if a function of that code happened to
  be alive at the moment of the walk. One made per call in a namespace that is no module's is compiled without
  them, as the walk mostly left it.
- **What is asked later without a frame is answered from what was noted then** (`inline.note_function_dicts`,
  `code_dicts`). A caller's compile wants its callee's dicts; a recompile requested from Python - a callee landed, a
  late re-tier - has no frame behind it. Each request whose dicts were found notes, per code object, the same two
  ways back to them: the function and the module, each weakly.
- **A code object seen in two pairs of dicts is compiled for neither**, as it was when the walk found two: a
  request whose dicts - or whose addresses, when the dicts cannot be found - differ from the pair last noted, still
  there, marks it. (A function of such a code that first runs after the code was optimized for another pair fails
  the entry check, sixty-four times; the storm's request comes from one of its frames, and names the other pair.)

Nothing of this is on a hot path: the hook does it where it queues a request, a handful of times in a code's life.

Three things fell out of threading it through. The queues were released under the runtime lock, each entry's
reference dropped there - possibly a code object's last, with whatever its going sets off; they are detached under
the lock and released after it. A tier-up that could not be queued for want of memory left `MemoryError` set behind
a frame that went on to run. And `CodeMap` took a plain lock in a weakref callback that a collection can run on a
thread already inside the map's own locked region; the lock is re-entrant now.

## What a type pointer does not say

The second walk answered: *is this address a live type, and which?* A feedback word holds a borrowed type pointer
(docs/16) - the recording path touches no refcount - which can outlive its type, so a readout must never dereference
one. It looked the address up among every live type instead: `object`'s subclass graph, walked in C inside a
stop-the-world pause because `type.__subclasses__` crashed when walked while another thread freed a class (docs/45).
Once per readout; and an optimizing compile reads out its own buffer and each callee's, several times over.

The recording code knows what it records, at the one moment it matters: when a site sees a type for the *first*
time and stores its address into a word - the cold arm of the state machine, taken once or twice per word in a
code's life. There it now calls `paal_feedback_note_type`, and the runtime keeps what was noted:

- **A registry of noted types, by address**, each held by a weak reference. A readout resolves an address against
  it (`_rt.noted_type`): the type noted there if it still lives, else nothing. No walk, no pause, and the answer is
  exact - an address the generated code never recorded as a type (a callee's code object not compiled yet, the
  commonest thing a CALL site's word holds) is simply not there.
- **The call is made mid-instruction, the frame not at a safepoint**, so the helper does only what cannot collect,
  run Python or let go of the thread state: a mutex taken without detaching, a container insert, an incref. A weak
  reference is an allocation, so it is not made there: the registry takes a *strong* reference, and a compile
  thread - every poll of its loop, and every readout - trades it for a weak one (`paal_noted_types_settle`),
  dropping the strong one outside the registry's mutex.
- **Under that mutex no reference is let go of - not even one that cannot be the last.** A decref by a thread that
  does not own the object can have to queue it for the thread that does, behind a lock that is waited for
  *detached*: a thread parked there holding the registry's mutex, a second waiting for the mutex without detaching,
  a third asking for the world to stop - three threads waiting for each other. (A class's reference count is biased
  so that this queueing does not happen to it; that is CPython's arrangement, not something to lean a lock on.) So
  whether an entry's type still lives is asked of its weak reference without taking one (`PyWeakref_IsDead`), and
  what the sweep drops is released after the mutex.
- **So a recorded class is kept by the runtime until a compile thread next looks**: a poll (10 to 50 ms) or the gap
  between two readouts of a compile in flight. Freeing deferred a little; never a pin. The static types are
  immortal and only marked.
- **An address is a type's while the type lives.** An entry whose type died is the next type's when one is noted at
  that address. A word that already held the dead type's address is not noted again by a type that lands there -
  the recording code sees the same pointer - and reads back unresolved: a site not specialized, as with any type
  that is gone. Dead entries are swept when the registry has doubled.

`_rt.live_types` and its stop-the-world are deleted.

## The pauses a thread sees

`python -m paal.tools.bench_real warmup [workload]` now runs a second thread that does nothing but read the clock,
and counts every gap of more than a millisecond between two readings: a pause, whoever asked for it. The collector's
own runs are timed beside them, from its callbacks. And `--ballast-objects N --ballast-classes N` makes the process
larger first - N small lists, N classes, held for the run and frozen out of the collector's work - which is what a
pause that walks the heap, or every class, grows with.

`sql_render` from `install` to idle, this container (22 cores, nothing else running), one run each. "Before" is the
tree at 66ae79b with this tool copied onto it; "after" is this commit:

`python -m paal.tools.bench_real warmup sql_render`

|                                        |   before |    after |
|----------------------------------------|---------:|---------:|
| pauses of over 1 ms                    |      582 |      142 |
| ... in all                             | 6,850 ms | 3,585 ms |
| ... of the run                         |     5.3% |     2.8% |
| the longest                            |  60.6 ms |  59.0 ms |
| the collector's runs                   |       66 |       71 |
| even with the interpreter in work done |    110 s |     60 s |

`python -m paal.tools.bench_real warmup sql_render --ballast-objects 3000000 --ballast-classes 20000`

|                                                      |       before |       after |
|------------------------------------------------------|-------------:|------------:|
| pauses of over 1 ms                                  |        4,291 |          10 |
| ... in all                                           |    43,669 ms |    1,932 ms |
| ... of the run                                       |        25.6% |        1.5% |
| the longest                                          |     290.0 ms |    283.5 ms |
| the collector's runs                                 |            5 |           5 |
| a call during the warm-up, against the interpreter's |  1.2x - 1.7x | 0.8x - 1.1x |
| even with the interpreter in work done               | not in 170 s |        40 s |

After, the pauses are two per run of the collector and nothing else: 142 for 71 runs, 10 for 5. (Three "after" runs
of each were made as this went through its versions: 137, 136 and 142 pauses plain, 10 each time with the ballast;
even with the interpreter at 60, 80 and 60 seconds, and at 30, 50 and 40.) The compiler's pauses are gone, and the
larger process shows what they were on their way to - a quarter of the run with every thread stopped, the program
slower than interpreted for as long as anything was compiling. What is left is the collector's own pause, close to
three hundred milliseconds at three million objects: that one is CPython's, and not this project's to fix.

The steady state is where it was. `python -m paal.tools.bench real sql_render marshal`, at 24337c4: `sql_render`
6,431,949 ns a call against the interpreter's 8,320,814 (0.77x), `marshal` 4,999,733 against 7,757,660 (0.64x) -
6,414,978 and 4,998,328 at 40c5040 (docs/62). The call the recording path gained is on its first-observation arm,
and the instrumented baseline is not what runs once a program has warmed up.

## A tier-up that went with its queue

One run of the suite in validating this failed a test that passes alone: `drive_to_optimized` gave up on a function
after a minute. Not this work's - the tree at 66ae79b does it too, given the order: a tier-up request still waiting
when a session ends is dropped with that session's queue, and in every later session of the process its code stayed
at baseline. The request's flag, left set, held off any other; the call count that would have made another had been
zeroed when the first was queued. A process has one session unless it is a test process, which has dozens, sharing
module-level functions. A state adopted into a new session with that flag set is now armed again
(`test_a_tier_up_dropped_with_its_sessions_queue_is_made_again`, which fails on the old tree in the thirty seconds
it allows).

## CPython's tests, and a compile of half a minute

`tools.soak` over the hundred and nine modules of docs/62, eleven at a time, on the last of this: a hundred and
eight the same as run plainly, and `test_descr.test_slots`, which counts `gc.get_objects()` while the compile thread
works (CAVEATS.md). The first version's run is above - it found the namespace a waiting request kept.

The run between them lost two modules another way: `test_exceptions` and `test_dis`, each with every test passed,
and then `paal JIT thread did not stop` out of `shutdown()`. So had `test_shlex` in the run before, which was put
down to a loaded machine. It was not the machine. One compile takes longer than the thirty seconds `shutdown()`
waits for a compile in flight: `re`'s parser, `_parser.py:_parse`, eight kilobytes of bytecode - 30.5, 30.7 and 31.2
seconds at the optimizing tier in three processes on idle cores at 66ae79b, 32.0 at 59e73a2 (each compile timed by
a wrapper in a scratch script; `get_compiled_metadata(code)['compile_seconds']` is where the runtime keeps it).
Nearly everything imports `re`, its tier-up is requested late, and a soak child's queue is never empty when its
tests are done - a compile takes half a second on average, and there are hundreds of them. A child that called
`shutdown()` in the first second or two of that compile died of it; which children did was the clock's choice.

The tool now waits such a compile out - a thread that has been told to stop does, when its compile is done - and
says so on the module's line: nine of the last run's lines say `shutdown waited N s for the compile in flight`,
from 5 seconds to 30. A compile thread that has not stopped in fifteen minutes is still a dead child.

Neither thing behind it is changed here. `shutdown()` raises when a compile outlasts its wait, and `api.shutdown()`
then does not reach `uninstall()`: the hook stays in, with no thread to compile for it. And a compile of half a
minute is itself worth a look, on a runtime with one compile thread: sampled (a scratch script again), 85% of it is
pyqbe, and a third of the whole is `BSet.iter_from` - which shifts the whole set, a big integer as wide as the
function has temporaries, once per member it yields, under `fill_live` and `spill`.

## What still stops the world

The collector, for its own collections - which the compile thread's allocations bring on sooner. Nothing the
compiler asks for by name: `grep -n StopTheWorld paal/_rt/*.cc` finds nothing, and no `gc.` call is left in the
compile path. (`tools/footprint` and `bench_real calls` use `gc.get_objects`, as tools.)

## Tests

`test_request_origin.py`: a request from the hook says where it came from - a live weak reference to its function,
the two addresses - and one from outside the hook nothing; one made while an exception is being thrown into a
generator keeps the exception and takes only the addresses; a waiting request holds nothing of its frame's (the
namespace is collected with the request still queued). What is noted: found through the function, through the module
when the function is gone, through nothing when both are - and never kept alive by having been noted; a module's
dicts found by their addresses once it is in `sys.modules`, a dict that merely names a module not; two namespaces
over one code object told apart, also when one of them can no longer be found. Compiled from it: a body from another
namespace spliced with `gc.get_referrers` patched to tell if it is ever called (it is not); a function made per call
compiled for its module's dicts; one code object run in two namespaces - alternately, and the second only after the
code was optimized for the first - right in both, entered for neither, its deopts at rest; a dropped namespace
finalized by the very next collection (CPython's test, in short); a namespace not kept by having been compiled.

`test_noted_types.py`: a noted type resolves at its address and nothing else does; a static type is only marked;
noting does not keep a type, and what "until it is settled" means; dead entries are swept; an address noted again is
the new type's; noting from eight threads while another settles. And the generated code's side: an operand's type, a
class called and a callable instance's type each resolve after being recorded; a recorded class is freed once it is
dropped; classes made and recorded on six threads while the compile thread works.
