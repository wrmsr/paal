# 43 — the rest of the call shapes, attribute stores, iteration, wider inlining

Doc 42 made plain function calls direct and cached global loads. This stretch covered the remaining everyday shapes
glue code is made of, each again one of CPython's own specializations transcribed:

- C-function and method-descriptor calls, class instantiation, keyword and default arguments;
- attribute stores;
- iteration and tuple unpacking;
- truth tests;
- inlining for calls with arguments and plain global functions;
- two-class call sites.

A second glue suite was added to find what was still slow. Opto ÷ ceval time at steady state; below 1.00× beats the
interpreter:

| glue        | doc 42 | now   | | glue2        | first run | now   |
|-------------|--------|-------|-|--------------|-----------|-------|
| attr_sum    | 0.78×  | 0.80× | | make_objects | 2.05×     | 1.10× |
| method_sum  | 0.52×  | 0.56× | | kw_calls     | 1.34×     | 0.94× |
| filter_map  | 0.87×  | 0.70× | | fstrings     | 1.07×     | 1.03× |
| dict_get    | 0.91×  | 0.78× | | dict_items   | 1.26×     | 0.61× |
| bimorphic   | 1.10×  | 0.40× | | type_checks  | 1.35×     | 1.14× |
| call_chain  | 1.26×  | 0.98× | | try_except   | 0.93×     | 0.97× |
| slots_dot   | 0.90×  | 0.53× | | str_methods  | 0.90×     | 0.87× |
|             |        |       | | attr_update  | 1.93×     | 0.74× |

(Single runs; each ratio moves by about ±0.05 between runs. attr_sum, method_sum and try_except are within that
spread.)

The `glue2` suite (`python -m paal.tools.bench glue2`) covers what the first leaves out:

- building objects;
- keyword calls;
- f-strings;
- dict items;
- isinstance/len branching;
- exceptions as control flow;
- string methods;
- attribute read-modify-write.


## Calls

All in `paal_call_py` / `paal_call_kw_py`, the optimizing tier's CALL helpers (doc 42), which consume the call window
on every path.

- **C functions** (`CALL_BUILTIN_O`, `_FAST`, `_FAST_WITH_KEYWORDS`): a builtin function is called directly, its
  arguments borrowed straight off the stack.
- **Method descriptors** (`CALL_METHOD_DESCRIPTOR_O`, `_NOARGS`, `_FAST`, `_FAST_WITH_KEYWORDS`): `list.append`,
  `dict.get`, `str.upper` and the like, when `self` is exactly the descriptor's type.
- **Builtin types** (`CALL_BUILTIN_CLASS`): `int(x)`, `str(x)` and the like, through the type's own vectorcall.
- **`isinstance` and `len`** (`CALL_ISINSTANCE`, `CALL_LEN`): recognized by the interpreter's own callable cache,
  they call `PyObject_IsInstance` / `PyObject_Length` directly, without the builtin's argument parsing or result
  boxing. type_checks 1.34× → 1.14×.

  These three shapes compare flags exactly and check the machine-stack limit where CPython does. A builtin call from
  jitted code went from 61 ns to 43 ns.
- **Class instantiation** (`CALL_ALLOC_AND_ENTER_INIT`, without its per-site cache). The class must have:
  - metaclass `type`;
  - object's `tp_new`;
  - the generic allocator;
  - a heap type, not abstract;
  - an `__init__` that is a plain function.

  paal allocates, pushes `__init__`'s frame with the arguments moved in, insists the result is None (the same
  TypeError as `EXIT_INIT_CHECK`), and returns `self`.

  An `__init__` that needs defaults, or is called with keywords, is bound through `paal_bind_args` (below), with
  `self`'s slot holding a placeholder so that a `self=` keyword counts as a duplicate. Binding happens *before*
  allocating, so an abandoned instance never has its `__del__` run without its `__init__`.
- **Keywords and defaults** (`CALL_KW_PY`, `CALL_PY_GENERAL`). `paal_bind_args` transcribes ceval's
  `initialize_locals` for functions with neither `*args` nor `**kwargs`. The whole binding is planned before anything
  moves; any irregularity releases the default references taken and leaves the call to the general path, which raises
  the interpreter's exact TypeError.

Tests are in `test_direct_calls.py` and `test_call_binding.py`: every shape, every way out (a subclass receiver, a
wrong `self` type, ABCMeta and `__abstractmethods__`, `__new__`, a custom metaclass, `__init__` returning non-None),
every binding error message, and defaults changed after tier-up. Each has a negative control. One was itself a lesson:
a binding control that put a keyword in the wrong parameter was *absorbed* by the binder's own fail-safes - the
misplacement surfaced as a missing argument, which falls back to the correct general path - so the control that
counts takes a default from the wrong position.


## Attribute stores: STORE_ATTR_INSTANCE_VALUE / STORE_ATTR_SLOT

`STORE_ATTR` always ran the generic `PyObject_SetAttr`. It is now instrumented (the owner's type recorded), and
`_rt.plan_store_attr` repeats `_Py_Specialize_StoreAttr`'s analysis:

- generic setattr;
- either the name in no class of the MRO with the instances' inline values holding it at a shared-keys index, or a
  writable object member.

The store itself is a C helper, because CPython's locks the object and publishes with a release store, and QBE can
express neither on arm64. It:

1. locks the object;
2. re-checks the type version (for inline values: no materialized dict, values valid);
3. steals the value in;
4. adds to the insertion order if the slot was empty;
5. unlocks;
6. releases the old value.

That insertion-order update matters: `vars()` order is observable, and the negative control without it fails.
make_objects 2.05× → 1.08×, attr_update 1.93× → 0.81×.


## Iteration, unpacking, truth tests

- **`FOR_ITER` over list, tuple and range iterators** runs inline, each needing the iterator uniquely referenced, as
  CPython's free-threaded variants do. The list path transcribes `_PyList_GetItemRefNoLock`: size and capacity
  checks, try-incref on the item.

  CPython's `_ITER_CHECK_LIST` asks for the list owned by this thread **and** shared. `listobject.c`'s own lock-free
  reader, and `_PyList_GetItemRefNoLock`'s precondition, accept owned **or** shared. The weaker condition is the sound
  one: a non-owner resize first marks the list shared, so the old array is freed through QSBR. paal uses it.
- **Tuple unpacking** (`UNPACK_SEQUENCE_TWO_TUPLE` / `_TUPLE`): an exact tuple of the right size gives new
  references to its items inline. dict_items 1.26× → 0.65×: the generic unpack helper was most of that loop.
- **`TO_BOOL`** for bool, int, None, str and list, from feedback. type_checks did not move: its cost was in the
  `isinstance` and `len` calls (above).
- **`FORMAT_SIMPLE`** passes an exact `str` through, as CPython does. A subclass, whose `__format__` may be overridden,
  takes the generic path.


## Wider inlining

- **Plain global functions.** CALL sites record the callee's code object in the feedback buffer. The address resolves
  only against code objects the runtime holds alive (`CodeMap.by_address`), never by dereferencing it. A pure leaf
  callee is spliced in, guarded by "a plain function running this code, no receiver". A pure body reads only its
  arguments, so which function object carries the code doesn't matter.
- **Calls with arguments.** A method load is now matched with the CALL that consumes it past the arguments'
  computation (`v.dot(w)`). A body's reads off an argument (or any owner in a function-call plan) are planned from the
  callee's own feedback, each with its own type-version guard, which makes those bodies pure. An argument computed
  with a side effect still runs exactly once: an inline deopt re-runs only the CALL, from the already computed window.

  slots_dot 0.90× → 0.50×, call_chain 1.26× → 1.00×.
- **Two-class call sites.** LOAD_ATTR feedback records up to two receiver types (a second word; a third type marks it
  polymorphic). A method load seeing two classes gets a two-way method cache, a chain of the usual entries with their
  own guards (bimorphic 1.10× → 0.80×). The CALL then gets an inline plan for each class, each specialized from its
  own callee's feedback and with its own scratch frame, dispatched on the callable (→ 0.40×). A negative control that
  always takes the second arm crashes outright: the guard is load-bearing.


## Fuzzing, and two crashes it found

`tests/test_fuzz_glue.py` generates seeded random functions from statement templates covering everything the
optimizing tier specializes:

- attribute reads, writes and deletes on ordinary and `__slots__` instances;
- one- and two-class methods; global, keyword and default-argument calls; instantiation; C calls;
- list, tuple and range iteration; unpacking; truth tests; dict lookups and stores;
- try/except/finally, `with`, exceptions raised in callees;
- comprehensions, lambdas, global writes, nested loops, f-strings, big ints;
- objects whose finalizer rebinds a global (so cached global loads miss mid-loop) and occasionally collects;
- generators (run by the interpreter) calling jitted code and raising through it, recursion, and jitted →
  interpreted → jitted bounces.

Each function runs in the interpreter, is driven to the optimizing tier on typical inputs, and must then agree with
the interpreter on typical and atypical inputs (other classes, missing attributes, big ints, floats, None): values,
exception types and messages. Odd seeds run the jitted side on a worker thread. Two crash-only variants run the
compiled functions on four threads over shared, mutating inputs; the *chaos* variant adds a thread that toggles
monitoring events, collects, swaps a method and churns globals. 6 + 3 + 3 seeds run with the suite; 80 deterministic
and 24 chaos seeds were swept clean (`PAAL_FUZZ_SEEDS` widens a run).

It found two crashes, both pre-existing, both where deopts meet the free-threaded build:

- **Native frames ran on the shared bytecode.** In the free-threaded build each thread specializes its own copy of a
  code object's bytecode. A frame starts on the shared copy when its thread has none yet, and ceval moves it to the
  thread's copy (creating it) at `RESUME`. Native code never executes `RESUME`, so a frame paal ran on a non-main
  thread stayed on the shared copy. When it deopted, ceval resumed it there, mid-function. Two threads then
  specialized one instruction at once and tore its inline cache (a `BINARY_OP_EXTEND` calling through a garbage
  descriptor).

  The fix: `paal_rt_run_native` does what `RESUME`'s `_LOAD_BYTECODE` does. A frame not on its thread's copy is
  switched to it when that copy exists. When it doesn't, that one call runs in ceval, whose `RESUME` creates the copy
  every later frame then starts on. (`_PyCode_GetTLBC`, which creates a copy, isn't exported.)
- **Deopts dropped `EXTENDED_ARG` prefixes.** The decoder folds `EXTENDED_ARG` into the following instruction and kept
  only that instruction's offset. A deopt resuming the interpreter *at* such an instruction made ceval read only the
  low byte of its oparg. A long loop's `JUMP_BACKWARD`, deopted at the back-edge by a monitoring tool attaching from
  another thread, jumped into the middle of an instruction and ran its cache words as code.

  The fix: every ceval resume (whole-frame deopts, the post-call debugger deopt, inline deopts) now uses
  `resume_offset`, the start of the prefix. A deterministic test (a call-free loop with an extended back-edge,
  monitoring attached from another thread) segfaults without the fix.

Two things the fuzzer showed that were not bugs:

- **Frequent explicit `gc.collect()` calls starve the JIT thread.** Each one stops the world, and drives timed out
  behind a growing compile queue.
- **Tier-up failures were silent.** A tier-up whose optimizing compile failed kept the baseline silently; the
  failure is now retrievable through `get_compile_failure`.


## Soundness

- **Type feedback dereferenced recorded pointers.** The readout turned a recorded type pointer back into an object
  with `ctypes.cast(addr, py_object).value`, which dereferences and increfs whatever is at the address: a type that
  had died, or memory since reused. Readouts now look the address up among the live types (every live type is
  reachable through `object`'s subclass lists, ~1 ms). A test reads back a dead type as None.
- **Refcount balance.** `test_refcounts.py` gained a corpus covering every path from docs 42–43:
  - globals;
  - direct and inlined calls, with big ints taking the inlined body's deopt;
  - instantiation, C calls, stores;
  - uncached method loads;
  - iteration.

  1000 rounds must leave every touched object's refcount and the allocator's block count where they were. A negative
  control (the store helper not releasing the old value) shows as +2000.
- **The open flake from doc 42** did not recur: seven full parallel runs in a separate worktree, on top of twelve
  before.


## Smaller things

- The hook reads `co_extra` inline (the holder struct transcribed) instead of through `PyUnstable_Code_GetExtra`.
- Its per-thread disable flag uses the initial-exec TLS model on Linux, so reading it no longer costs a
  `__tls_get_addr` call.


## Next

- **Loop-carried unboxing for `for` loops.** The region whitelist (doc 26) admits only `while`-loop shapes. Admitting
  FOR_ITER and cached attribute reads would carry accumulators like attr_sum's `t` unboxed. Each exit and deopt edge
  must flush carried state, and that needs the same care as doc 26.
- **The call cost that remains.** A non-inlined jitted-to-jitted call is still ~58 ns against ~30: the C-stack
  recursion through the hook, which CPython's in-loop frame push avoids.
- **Nested inlining.** call_chain (`top -> mid -> leaf`) inlines only its innermost call: a body containing a call is
  not pure. Inlining a pure call *inside* an inlined body would make the whole chain one loop; the inner body's
  `LOAD_GLOBAL` must then read the callee function's globals, not the running frame's.
- **Instantiation's `__init__` lookup** goes through the type cache on every call (~3% of make_objects). CPython's
  per-type `_spec_cache.init` cannot be borrowed: `PyType_Modified` does not clear it, so it is valid only together
  with a version kept in CPython's own instruction cache.

`make check` clean. JIT suite (`make test-fast`): 545 passed, 1 xfailed. Full tree (`make test-par`): 2371 passed,
130 skipped, 8 xfailed.
