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
- **Replaced compiles are kept by default.** When a function is recompiled (tier-up, re-tier), the code it replaces
  and that code's metadata - which pins the classes, functions and cells whose addresses it baked in - are retained
  until the code object dies unless opt-in zero-STW code-memory reclamation (`reclaim_code` /
  `_rt.reclaim_code_memory()`, docs/118) is enabled. So by default a class referenced by a recompiled function's caches
  holds a few extra references for as long as that function's code object lives (at most a handful of compiles per
  function). `get_code_state(fn)['retired']` counts them.
- **What compiled code names, it keeps.** A function, class, builtin or module that code compiled by the hir
  engine read as a global is held by that code (docs/76: the read is a guard and the object itself) - as the
  built-in tier's caches hold the functions and classes they guard for. Rebinding or deleting the global is seen
  at once; the object it named is freed when the compiled code that named it is, not before.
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
  `test_weakref` (`test_callback_in_cycle_resurrection`, `test_clearing_weakrefs_in_gc`) makes a class, drops it,
  collects, and expects its weak reference's callback to have run - and under the HIR engine finds it has not, while
  Tier-1 recording code holds the note. The next collection gets it. (The rote engine records nothing, and does not
  have this.)
- **`gc.collect()` may find a collection already running, and do nothing.** CPython's starts no collection while
  one is in progress on another thread - it returns 0 at once - and the compile thread's allocations bring
  collections on, on that thread, each as long as the heap is large. So `gc.collect()` followed by a look at what
  was freed (a weak reference, a `__del__`'s flag) can find a cycle made a moment ago still alive: the collection in
  progress had passed it by, and the one asked for never ran. This is CPython's, with any second thread that
  allocates (ten lines show it with no JIT at all - docs/66); paal brings the thread. CPython's own tests assume
  the collection they ask for (`test_list.test_free_after_iterating`, `test_descr.test_cycle_through_dict`), and
  `paal.tools.soak` gives it to them, by asking again.
- **No stop-the-world pauses from the compiler** (docs/63; but see the mode with no hook, below): it neither walks
  the heap nor the classes to find anything - the running code hands it what it needs. One thing is deferred by it, a little: a class first seen by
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
  are both at the optimizing tier (about 230 under hir's direct entries, which are on by default: docs/81), several
  times that while calls still alternate with the interpreter - and at
  the stack's end raises `RecursionError: Stack overflow`, as the interpreter does for recursion through C. With
  the default limit of 1,000 nothing changes; a program that raises the limit past some tens of thousands and
  relies on reaching it needs a larger thread stack under paal (CPython's `test_call.test_super_deep`, docs/72).

## Introspection of compiled code

- **Bytecode and specialization.** paal compiles each code object once per tier. CPython's own specialization of that
  code's bytecode, which `dis.dis(..., adaptive=True)` shows, does not reflect what the native code does (and at low
  JIT thresholds under hooked mode, paal may compile a function before CPython quickens its `CALL` sites, as observed
  by `test_dis.test_loop_quicken`).
- **PEP 523 eval-frame hook disables CPython inline frame push.** When the eval-frame hook is installed, CPython
  routes interpreted Python-to-Python calls through `_PyEval_EvalFrame` rather than pushing inline frames inside
  ceval, which holds one extra reference to call arguments on the caller stack while the callee runs until direct
  native entry takes over (`test_list.test_list_overwrite_local` observes `sys.getrefcount(x) == 2` instead of `1`
  under hooked mode, and passes under `--hookless`).
- **Instrumentation of a running frame.** When `sys.monitoring` or a debugger is enabled while a jitted frame runs,
  the frame moves to the interpreter at its next call boundary or back-edge (docs/41). Events between the enabling and
  that point are not reported for that frame.

## The compiler shares the interpreter

HIR lifting, optimization, and metadata commits are Python running on background threads (`jit-worker-*`, lazy
ephemeral `jit-scratch-*` threads that retire after ~150 ms idle to return mimalloc segments to the OS, and a single
`jit-clean` committer thread when `compile_workers > 1`) in the program's interpreter - with the program's builtins and
standard library. (In installed releases, QBE+ASM backend compilation is offloaded to isolated worker subprocesses by
default; see below.) Nothing guards the in-process frontend against monkey-patching the interpreter.

- **A program that replaces what the compiler calls can break a compile.** `builtins.len` swapped for something
  else while a compile runs gives the compiler that something else: wrong code, not a refusal. CPython's
  `test.test_dynamic` does exactly this (`len` is `lambda x: 4` for a few microseconds at a time) and crashed about
  once in two hundred runs (docs/75); the soak does not run that module. The JIT is for programs that do not do
  this.
- **Finalizers can run on a compile thread** - a collection that happens there runs them - with the JIT off for
  that thread: they run in the interpreter. So the `__del__`s of a program of one thread run *beside* its code, not
  only between its instructions, as they do in any free-threaded program with a second thread that allocates.
  CPython's `test_queue` has a test written for one thread (`test_reentrancy`: a `__del__` and a loop that each
  take the next number and put it on a queue, which is then expected in order) and it fails under the JIT when a
  collection on the compile thread runs those `__del__`s - docs/87; `x/finalizerthread.py` shows the same failure
  with no JIT and a thread that only allocates, and none in a run where no other thread collected.

## Subprocesses, bundled prepack, and `os.fork()`

- **Installed-release defaults vs. dev checkouts (`self_accel='prepack'`).** In an installed wheel release (where
  `paal.__about__.__revision__` is stamped at build time), bare `paal.install()` defaults to `self_accel='prepack'`
  with a frozen, read-only bundled Vault (`use_bundled=True`, `read_only=True`, `use_reloc_worker=True`,
  `worker_preload_cache=True`, `preload_self=True`, `lazy_compiler=True`). `paal` preloads precompiled native code for
  its own Vault/compiler modules from the wheel and never writes to disk unless explicitly configured with a writable
  `cache_dir` and `read_only=False`. Unstamped dev checkouts keep `self_accel='off'` and `vault=None`. Because Vault
  artifacts are keyed by `entry_mode` and the bundled prepack targets `entry_mode='hook'` (the default), running with
  `hookless=True` (`entry_mode='vectorcall'`) still accelerates QBE+ASM inside the worker subprocess (which runs in
  hooked mode) while parent-process HIR frontend passes run interpreted.
- **Lazy compiler worker subprocesses.** When `use_reloc_worker=True` (default in installed releases) or
  `compile_workers > 0` with `self_accel='off'`, the first cold compile miss lazily spawns a persistent backend worker
  subprocess (`python -m paal.hir.vault.worker` or `python -m paal.mir.worker`) in its own session
  (`start_new_session=True`, ignoring `SIGINT`, and guarded by a zero-poll `pidfd_open`/`kqueue` parent-death
  watchdog). This adds a child Python process to `ps`, container memory, and `RLIMIT_NPROC` accounting; the worker
  inherits `os.environ` (with `PAAL_CONFIG=false`) and `sys.path`, and shares `stderr` for diagnostics. Opt out via
  `vault=False` or `VaultConfig(use_reloc_worker=False)`.
- **`os.fork()` quiescing and child behavior.** `paal` registers an `os.register_at_fork` hook (`paal.workers.fork`).
  Before `fork()`, it cooperatively cancels in-flight compiles (re-enqueuing them so none are marked failed), aborts
  only actively mid-RPC worker subprocesses while keeping idle parent workers warm, and OS-joins all `jit-worker`,
  `jit-scratch`, and `jit-clean` threads so single-threaded programs fork without CPython's multi-threaded
  `DeprecationWarning`. If compiles are actively in flight at `fork()`, this adds a brief quiesce pause (typically a
  few milliseconds; up to ~50 ms if another user thread delays QSBR drain during scratch-thread retirement). In the
  child process, parent's already-compiled native code stays live, inherited worker pipe FDs are closed without
  disturbing the parent's workers, and the child restarts its own `jit-worker` threads (lazily spawning its own worker
  subprocesses if it compiles new functions).

## The hir engine (`install(engine='hir')`, docs/74)

What is said above of the optimizing tier's values outside the frame holds for it in kind; these are its own terms.

- **Locals kept as machine numbers.** A local the result of typed arithmetic is stored to has no object until
  something needs one: its frame slot goes on showing what it showed. Everything that can look from this thread -
  a callee, a signal's handler, an iterator's `__next__`, a finalizer, a traceback - finds the real value: the
  local gets its object first. Another thread reading this thread's frame while it is between two such points
  (`sys._current_frames()`) can see the earlier value.
- **Which object a number is.** When such a local gets its object, it is the one its slot already shows if that
  is an int or a float of exactly its value, and a new one otherwise. So a local not stored to stays one object,
  as in the interpreter; and `x = x + 0.0` can leave `x` the object it was, where the interpreter makes a new one
  (the language allows either for immutable values).
- **Spliced calls have no frames**, as inlined ones above, and nothing runs inside one that would look: what a
  spliced body cannot do without running Python it does not do - the call is made after all, or (once the body
  has stored something) the interpreter finishes the callee from a frame made for it there, which shows the
  callee where it stands (docs/79).
- **What an attribute store inside a spliced method replaces is freed when the method's body ends**, not at the
  store: `self._buf = new` in a method spliced into its caller releases the old `_buf` a few instructions later,
  back in the caller. A finalizer run by that release finds the caller's frame at the call, and no frame of the
  method's. (Objects freed slightly later: "Timing and freeing" above.)
- **A frame with a frame object is handed to the interpreter** at the next call it makes, unless the function has
  been compiled to read its frame afresh after every call (which it is after leaving 64 times). Nothing differs
  but speed.
- **An AttributeError nothing could see is not made** (docs/78). `try: return self._x` / `except AttributeError:`
  with a body that only loads locals and constants before the handler ends (`pass`, `return default`), and
  likewise `del self._x`: where the attribute is absent the code goes on in the handler's body. No exception
  object, no traceback, no `__getattr__`-less message is created, so nothing that counts or traces exceptions
  sees one (`sys.monitoring`'s `RAISE` is the interpreter's: instrumented code is not compiled). Only while the
  module's `AttributeError` is the builtin; the built-in optimizing tier does the same for `pass` (docs/54).
- **Out of memory while a frame is being handed to the interpreter is fatal** (`Py_FatalError`): the frame is
  then neither this code's nor the interpreter's.
- **Cross-object memory visibility (`memory_model='strict'` vs `'relaxed'`).** By default (`memory_model='strict'`),
  the HIR engine preserves cross-object linearizability across shared mutable heap reads and writes: mutable
  attribute, global, cell, and container loads are not hoisted out of loops or forwarded across intervening
  shared-heap reads/writes of other mutable objects. Passing `memory_model='relaxed'` (via `install(memory_model='relaxed')`,
  `Config(memory_model='relaxed')`, or `--memory-model relaxed`) opts into aggressive cross-object LICM,
  write-through scalar field caching, and load forwarding for additional hot-loop throughput; under `'relaxed'`, a
  loop or block without Python-level synchronization (locks, events, calls) can observe a cached value of one shared
  attribute/global alongside a fresher read of another shared container (similar to Java/C++ non-atomic hoisting).

## With no eval-frame hook (`install(engine='hir', hookless=True)`, paal.hookless)

- **Stop-the-world pauses.** Unlike everything above (docs/63), this mode makes them: a function's `vectorcall`
  is changed inside one, as CPython's own `PyFunction_SetVectorcall` changes it. During compile bursts they are
  batched to at most one every 50 ms on the compile thread, and flushed eagerly when the compile queue drains (or on
  `wait_jit_idle()`).
- **Ephemeral closure factories and brief batch references.** Waiting functions are held weakly in `swap_pending`,
  and once a single code object has queued 64 distinct function instances it stops queueing further ones (so one-shot
  closure factories do not keep triggering stop-the-world swaps). While a `swap_vectorcalls()` batch is actively
  running, the functions in that batch are briefly held strongly in a local list until the stop-the-world completes.
- **Functions keep the entry.** After `shutdown()` a function that was given paal's entry still has it; it then
  runs the function in the interpreter. Its version stays cleared, so the interpreter no longer specializes calls
  of it (`dis.dis(..., adaptive=True)` shows the generic `CALL`).
- **`sys.monitoring`'s optimizer tool id (5) is paal's** while such a session is installed, with `PY_START`
  enabled globally: `sys.monitoring.get_tool(5)` is `'paal'`, a program that wants that id cannot install, and
  `dis.dis(..., adaptive=True)` sees `INSTRUMENTED_RESUME` in place of `RESUME_CHECK`.
- **Generators and coroutines run in the interpreter.** Only the hook sees a generator's frame resumed.
- **Out of memory at a function's first call.** CPython instruments a code object the first time it starts while
  monitoring is on, and that allocates: with every allocation failing (`_testcapi.set_nomemory`), a function called
  for the first time raises MemoryError at its start, where the interpreter alone would have run it. CPython's
  `test_bytes` and `test_str` end their allocation-failure windows with such a call; `paal.tools.soak` makes that
  one call beforehand.
- **The interpreter is CPython's own**, with its specialized instructions. One difference from the mode with the
  hook follows: a property's getter given another vectorcall (`PyFunction_SetVectorcall`) is still run as it was
  at a read the interpreter has specialized - as in CPython with no JIT. Under the hook it is honoured.

