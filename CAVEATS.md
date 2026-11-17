# Caveats

Where paal's behavior can be told apart from CPython's interpreter, by design or as a known limitation. Full fidelity
is the default and the goal: nothing here changes raised exceptions or refcount correctness, and the two entries
that can change a result say so (the identity of a deferred float; an ABC's debugging helpers).
These are the corners where introspection, timing or resource accounting can see a difference. This is a living list:
each entry gets added when a case is met, without waiting for a full audit.

## Values that live outside the frame

- **Unboxed values in registers.** In the optimizing tier, an int or float the code is working on may exist only as a
  machine number, between the operation that made it and the next point where a real object is needed: a store, a
  call, a deopt, a return. Allocation is not considered observable. `gc.get_objects()`, `sys.getallocatedblocks()`
  and `tracemalloc` see fewer objects than under the interpreter. Future virtual records (docs/46) will follow the
  same rule.
- **Loop-carried locals.** A carried loop (docs/26, 44) keeps some int and float locals unboxed in scratch across
  iterations. Their frame slots (`frame.f_locals`, `locals()` from a callee) hold stale values until the loop exits or
  something forces a flush. The flush points are:
  - every exit, deopt and error edge;
  - FOR_ITER's generic `__next__`, whose value is spilled and re-read;
  - the back-edge's pending work: signal handlers and other pending calls (docs/45).
  - **Not flushed:** a finalizer (`__del__`) that runs mid-iteration because a STORE_FAST released an object's last
    reference. It can read stale values through the frame, and a value it rebinds that way is overwritten at the next
    flush.
- **Deferred float locals** (docs/48). A float local assigned from a float operation in the optimizing tier is kept as a
  machine double; its frame slot keeps a stale box. The slot is brought up to date:
  - before any operation that can run Python (a call, a generic operation), so a callee reading its caller's frame
    sees current values;
  - on every deopt and on an exception leaving the frame, so the interpreter and tracebacks see them;
  - at the back-edge's pending work, and before FOR_ITER's generic `__next__`;
  - at a block's end, for a local the code after reads from the frame.

  Python that runs at any of those points and rebinds a local through `f_locals` is honored: the local is read back.
  Between them a local can stay stale across blocks and loop iterations, and a dead one (stored again before any read)
  until the next such point. On return it is written
  back only if the frame has a frame object (`sys._getframe()`, a traceback): otherwise nothing can see it. Not covered,
  as for carried locals: a finalizer run by a closed value mid-block, and anything that reads frames asynchronously.
- **Deferred int locals** (docs/58). The same, for an int local assigned from a specialized int operation (`+`, `-`,
  `*` on compact ints) or a small-int constant: kept as a machine int, its frame slot brought up to date at the same
  points and read back after them. An int local is never fed by a copy of another local or by a constant outside
  the small-int cache, so which object a name is bound to is what it is under the interpreter.
- **The identity of a deferred float.** A float local copied from another (`zr = tr`) or assigned a float constant
  is kept as a double too, and each local is boxed on its own when a box is needed. So after `zr = tr`, `zr is tr` can
  be False where the interpreter's is True, and a local assigned `0.5` need not be the constant's own object. This one
  is a difference in a program's result, for a program that compares floats with `is`; values, `==` and hashes are
  unaffected.
- **Sampling profilers.** A profiler sampling from a signal handler at a back-edge sees real locals (docs/45). One
  that reads frames asynchronously, such as py-spy reading process memory, can see a carried local's stale slot, or no
  value at all for an intermediate held only in a register.
- **Inlined bodies with a cold path** (docs/50). A small function whose body branches - `if v is None: <raise>;
  return v` - is spliced into its caller with the branch not taken bet cold: reaching it hands the call to the
  interpreter, which runs it with a real frame. The bet is only about speed: a cold path that turns out to be the
  common one costs a deopt per call until the runtime notices (64 deopts) and recompiles the caller without such
  bodies. Nothing observable differs either way.
- **Inlined calls have no frames.** An inlined callee (docs/29, 43, 44) runs without a frame of its own. It cannot
  raise or call out in the middle: any guard miss or error re-runs the whole call in the interpreter, which then has a
  real frame. So tracebacks, `sys._getframe()` and profilers see a real frame for every call that does anything
  observable. Profilers simply never see the inlined call's frame. Under `sys.monitoring` the JIT steps aside, so PY_START and
  friends fire as usual.

## Objects created without their constructor running

- **Direct construction** (docs/45). A NamedTuple, or a class whose `__init__` only stores its arguments and
  constants (dataclass-generated or hand-written alike), is built by allocating it and storing the fields. Its
  `__new__` and `__init__` do not run as Python, unless monitoring wants their events.
  - Rebinding the `__new__` or `__init__` function's `__code__`, or the generated `__new__`'s private namespace, is
    checked on every construction.
  - A trace or profile hook that is not `sys.monitoring` (`sys.setprofile`, `sys.settrace`) and expects to see those
    frames won't.

## Answers remembered

- **isinstance against an ABC** (docs/60). In the optimizing tier the answer of `isinstance(x, SomeABC)` is
  remembered by the type of `x` and the ABC, each at its current version, for as long as `abc`'s invalidation counter
  (`abc.get_cache_token()`) stands: any `register`, and any change to either class, asks CPython again. That is what
  CPython's own two caches depend on, with one exception: the debugging helpers `SomeABC._abc_caches_clear()` and
  `SomeABC._abc_registry_clear()` empty those caches and move no counter. After one of them CPython computes the
  answer afresh, and paal still gives the one from before - until the next `register` anywhere. The two differ only
  if what the answer hangs on also changed without either version or the counter moving: a registry emptied by
  `_abc_registry_clear()`, or a `__subclasshook__` that reads state of its own. **This one can change a result.**

## Timing and freeing

- **Deferred freeing.** paal may release an object a little later than the interpreter would. Reference counts stay
  exact; only the moment changes. A finalizer can run slightly later or at a different point. QSBR quiescent-state
  reports are less frequent in long jitted loops (docs/40).
- **Replaced compiles are kept.** When a function is recompiled (tier-up, re-tier), the code it replaces and that
  code's metadata - which pins the classes, functions and cells whose addresses it baked in - are retained until the
  code object dies: another thread may still be running the old code, and there is no safe point to free it. So a
  class referenced by a recompiled function's caches holds a few extra references for as long as that function's
  code object lives (at most a handful of compiles per function). `get_code_state(fn)['retired']` counts them.
- **The compile threads take no signals** (docs/72): they block every asynchronous one, so the kernel delivers a
  signal - a CPU-time timer's above all - to a thread of the program's, as it did before the JIT was installed.
  A tool that sends a signal to *every* thread to sample it will not hear from these.
- **Compilation runs on its own thread** and allocates while it works. Code timed while a compile is in flight is
  perturbed, partly through stop-the-world collections. `paal.testing.wait_jit_idle` exists for measurements. So is
  code that counts objects: `len(gc.get_objects())` taken on either side of a few lines can differ, by what the
  compile thread made or freed in between (CPython's `test_descr.test_slots` checks exactly that, and fails under
  the JIT while compiles are in flight - docs/62). And code that assumes it is the only thread allocating:
  `_testcapi.set_nomemory`, the allocation-failure hook CPython's tests install around a call
  (`support.inject_memory_error_cm`), is swapped in and out with no thought for a second thread, and a thread
  allocating meanwhile can crash inside it - with paal installed the compile thread is one. (Any allocating thread
  does it, no JIT involved; `test_bytes` under the JIT died of it once in seven runs, and on an interpreter built
  with PGO and LTO seven times in twelve - docs/68. `paal.testing.keep_allocation_hook_in` is how paal's own
  soak and tests switch the hook without swapping it.) While the hook is in, the compile thread's allocations fail
  like everyone's: the compile is recorded failed, or not recorded at all, and the thread goes on to the next. And
  the program's own calls go on as they would without paal: a function the JIT has no room to keep state for, or
  to queue, runs in the interpreter.
- **A type the recording code has just met is kept until the compile thread next looks.** The first tier records the
  types its operations see, and the first time it sees one it notes it (docs/63): a reference, taken where the code
  runs and given up by the compile thread when it is next between compiles - a twentieth of a second at most when
  it is idle, as long as the compile in flight takes when it is not. A class made, used and dropped inside that
  time is not collected by a `gc.collect()` that comes before the compile thread has been round: CPython's
  `test_weakref`
  (`test_callback_in_cycle_resurrection`) makes a class, drops it, collects, and expects its weak reference's
  callback to have run - and under the built-in engine finds it has not, the first time that code runs compiled.
  The next collection gets it. (The rote engine records nothing, and does not have this.)
- **`gc.collect()` may find a collection already running, and do nothing.** CPython's starts no collection while
  one is in progress on another thread - it returns 0 at once - and the compile thread's allocations bring
  collections on, on that thread, each as long as the heap is large. So `gc.collect()` followed by a look at what
  was freed (a weak reference, a `__del__`'s flag) can find a cycle made a moment ago still alive: the collection in
  progress had passed it by, and the one asked for never ran. This is CPython's, with any second thread that
  allocates (ten lines show it with no JIT at all - docs/66); paal brings the thread. CPython's own tests assume
  the collection they ask for (`test_list.test_free_after_iterating`, `test_descr.test_cycle_through_dict`), and
  `paal.tools.soak` gives it to them, by asking again.
- **No stop-the-world pauses from the compiler** (docs/63): it neither walks the heap nor the classes to find
  anything - the running code hands it what it needs. One thing is deferred by it, a little: a class first seen by
  instrumented baseline code is held by the runtime until a compile thread next polls or reads feedback out (10 to
  50 ms; a compile in flight can stretch it to the gap between two of its readouts). The collector's own pauses
  remain, and the compile thread's allocations bring collections on sooner.
- **A function made per call in a namespace that is no module's** - `exec` into a plain dict, then a closure or a
  lambda made on every call - is compiled without its globals' forms and watched cells (docs/63): by the time its
  code is compiled the function is gone, and a dict that is not some module's cannot be found again without being
  held. The same function in a module, or one that lives on in any namespace, is compiled with them.

## Depth

- **Deep recursion uses the machine stack.** The interpreter makes a Python-to-Python call inside its own loop, on
  no machine stack at all, so with `sys.setrecursionlimit(100_000)` it recurses 90,000 deep in an 8 MB thread
  stack. Compiled code makes each call on the machine stack - about 150 bytes a level once the caller and callee
  are both at the optimizing tier, several times that while calls still alternate with the interpreter - and at
  the stack's end raises `RecursionError: Stack overflow`, as the interpreter does for recursion through C. With
  the default limit of 1,000 nothing changes; a program that raises the limit past some tens of thousands and
  relies on reaching it needs a larger thread stack under paal (CPython's `test_call.test_super_deep`, docs/72).

## Introspection of compiled code

- **Bytecode and specialization.** paal compiles each code object once per tier. CPython's own specialization of that
  code's bytecode, which `dis.dis(..., adaptive=True)` shows, does not reflect what the native code does.
- **Instrumentation of a running frame.** When `sys.monitoring` or a debugger is enabled while a jitted frame runs,
  the frame moves to the interpreter at its next call boundary or back-edge (docs/41). Events between the enabling and
  that point are not reported for that frame.
