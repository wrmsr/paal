# 42 — cached globals, direct calls, slot reads; four soundness and robustness fixes

Back to performance after doc 41's usability work. Four optimizations, each one of CPython's own specializations
transcribed, took the glue suite's call-heavy workloads from 2–2.3× slower than the interpreter to 0.9–1.3× (opto ÷
ceval time, steady state; below 1.00× beats the interpreter):

| workload    | doc 40 | now   | what moved it                                       |
|-------------|--------|-------|-----------------------------------------------------|
| attr_sum    | 0.78×  | 0.78× | (unchanged)                                         |
| method_sum  | 0.53×  | 0.52× | direct calls                                        |
| filter_map  | 0.91×  | 0.87× | direct calls                                        |
| dict_get    | 1.23×  | 0.91× | cached global loads                                 |
| bimorphic   | 2.10×  | 1.10× | direct calls, method loads without bound methods    |
| call_chain  | 2.25×  | 1.26× | cached global loads, direct calls                   |
| slots_dot   | 2.23×  | 0.90× | slot reads, direct calls                            |

(One run; across this session's runs each ratio moved by about ±0.05.)

Along the way four bugs turned up that had nothing to do with speed: a read of freed memory in how the generated
code closes values, a pyqbe failure mode that would have disabled the JIT for the rest of a process, code objects
colliding in the runtime's bookkeeping, and the optimizing tier never having been compiled for arm64 in any test.


## Cached global loads: LOAD_GLOBAL_MODULE / LOAD_GLOBAL_BUILTIN

Every global function, class and module reference went through `paal_load_global`, a C call doing a dict lookup in
globals and then builtins. CPython specializes this: it guards the globals dict's *keys version* and reads the value
from a cached entry index. A keys version identifies one key layout: adding or deleting a key resets it, and a version
once assigned is never reused. Rebinding a value (`G = 2` for an existing `G`) changes neither, which is why the value
itself is read at run time rather than cached.

The obstacle for paal: the compiler gets a code object, and a code object has no globals. CPython plans its cache from
the frame it's running. So paal does too, at run time: each `LOAD_GLOBAL` in optimized code gets a three-word **cell**
the slow path fills from the frame that missed (`paal_load_global_cached`), and the fast path reads it.

- **`guard`**: `(globals keys version << 32) | builtins keys version`, the latter 0 when the name is in globals.
- **`entry`**: `(version of the keys holding the name << 32) | byte offset of its entry's me_value`.
- **`throttle`**: refill backoff (below).

The fast path checks globals is an exact, shared dict at the guarded version; for a builtin, the same for builtins;
then that `entry`'s version matches the keys in hand, reads the value, and takes the reference with
`_Py_TryIncrefCompareStackRef` (a deferred function or class is pushed tagged: no refcount). Anything else - an empty
cell, a version that moved, a deleted value, a racing writer - takes the slow path, which does the ordinary lookup
(NameError included) and refills.

**Why two self-validating words.** Two threads missing at once both refill, and a reader can see one word from each.
Each word is written whole, and each carries the version it was computed against; since a version pins a layout, any
mix that passes every version check names the right offset. A single (version, offset) pair per word was the
requirement; the builtin form needs two versions and an offset, hence the split.

**One guard beyond CPython's.** The fast path holds a dict's keys without a lock. That is safe only because a *shared*
dict frees replaced keys through QSBR, so they outlive any reader who hasn't reached a quiescent point. CPython marks a
dict shared when it assigns its keys version. But a *copy* of a dict copies its keys object byte for byte, version
included, without the shared bit: `exec(code, dict(module.__dict__))` gives a dict whose keys match the cached version
and whose resize frees the old keys immediately. paal also tests the dict's shared bit (one byte, on a line the type
check already loaded). The slow path's refill marks the dict shared, as CPython's version assignment does.

**Refills back off** exponentially (1, 3, 7, … up to 4095 misses between refills): a site whose dicts keep changing
under it - two globals dicts alternating, a module adding names in a loop - costs an occasional scan, not one per
call. A module still being imported is the common benign case, and is why the plan can't be made once at compile time.

**Tier-up policy.** Code with no type-feedback site (no arithmetic, comparison or attribute read - `return len(x)`,
glue that only calls) never tiered up, because tier-up was armed by the feedback buffer's existence. Such code now gets
an empty buffer and tiers up too, at 64 native calls instead of 8: the gain is generic (cached globals, inline refcount
fast paths), so it waits for clearer evidence of heat before spending a ~0.25 s compile.

Tests (`test_global_cache.py`): both forms hit and stay hit; a rebound value is seen; a builtin shadowed by a new
global and unshadowed; a deleted global's NameError; the same code under other globals (a copy, custom builtins, a
dict subclass whose `__getitem__` must run every time, non-str keys); writers rebinding, adding and deleting globals and
shadowing a builtin while readers call through the cache.


## Direct Python calls: CALL_PY_EXACT_ARGS

A call from jitted code to a jitted function cost ~100 ns; the interpreter's costs ~30. paal has no `perf` here, so a
sampling profiler was improvised: `gdb` runs the interpreter, a `SIGPROF` interval timer stops it every 3 ms of CPU
time, and a gdb Python script records the stack. On a loop of calls, ~30% of samples were in the call machinery:
`PyObject_Vectorcall`, `_PyFunction_Vectorcall`, `_PyEval_Vector`, the argument copy that increfs every argument, the
hook's dispatch, and `__tls_get_addr` (libpython is a shared library, so its every `_PyThreadState_GET` is a call).

CPython's `CALL_PY_EXACT_ARGS` skips all of it: push the callee's frame on the data stack and *move* the arguments into
it. `paal_call_py` does the same with the same header-inline primitives (`_PyFrame_PushUnchecked`) when the callable is
a plain function taking exactly these positional arguments and the data-stack chunk has room, then evaluates the frame
through the installed hook (native code if compiled). A bound method object is unwrapped first
(`CALL_BOUND_METHOD_EXACT_ARGS`). Anything else - another callable, defaults to fill, keywords, `*args` - vectorcalls.

The window `[callable, self_or_null, args...]` is now *consumed* by the helper on every path, success or error: moved
into the callee frame, or closed. The caller's stackpointer drops below it before anything can run, as CPython's does.
So the generated CALL has no closes at all, and its error edge's fault depth is below the window.

A jitted-to-jitted call: 97 ns → 58 ns. Tests (`test_direct_calls.py`) cover every callee shape that must take the
general path, generators, closures, bound/static/class methods, exceptions and their tracebacks, recursion across
data-stack chunks and past the limit, refcount balance of moved arguments, and bound method objects. A negative control
(dropping `self` from the moved arguments) fails.


## Method loads without bound methods

An uncached method-form `LOAD_ATTR` (`obj.meth(...)` on a receiver whose type varies) pushed a *bound method* and a
NULL - an allocation and a deallocation per call. The optimizing tier now calls CPython's own
`_Py_LoadAttr_StackRefSteal`, which pushes `(function, self)` when the attribute is a plain method found on the type,
and `(attribute, NULL)` otherwise; the direct call then takes it. This is most of bimorphic's move.


## Slot reads: LOAD_ATTR_SLOT

The attribute cache covered ordinary classes' inline values (doc 39); a monomorphic read of a `__slots__` member at top
level still took the generic getattr. `_rt.plan_slot_attr` repeats specialize.c's `OBJECT_SLOT` analysis - generic
getattr, the name resolving to an object member descriptor of a base, not audited, the version stable across the
lookup - and the generated code guards the version, reads the member, try-increfs. A member descriptor is a data
descriptor, so no instance `__dict__` can shadow it. Tests: hits; an unset slot; a subclass; a property replacing the
member after tier-up; slots plus `__dict__`; writers replacing values on other threads.


## The close discipline (a read of freed memory)

The free-threaded GC's mark-alive pass dereferences *every* stackref between a running frame's localsplus and its
stackpointer - owned ones too, not only deferred ones. The generated code closed a CALL's window, and a generic
recipe's inputs, while those slots were still visible. Once one close freed its value, a later close that ran a
`__del__` which collected had the GC read freed memory.

How bad that was: mark-alive first tests the object's "tracked" bit, and a GC object's dealloc untracks it before
freeing, so the stale header usually reads as untracked and is skipped - or, if the block was reused, as its new
owner, which is merely kept alive one collection longer. A crash needed the page to have been decommitted in between.
So it was a read of freed memory, not an observed crash; it is still exactly what CPython 3.14's generated code avoids
by overwriting each input slot - with the result, or NULL - before closing it. paal now does the same: `_close_slot`
stores NULL first, and the generic path's input closes store the output bound for that slot if it's already
computed, else NULL. (Register-mode closes are of ints, which run no `__del__`.)

The uncached method load below is one step stricter than CPython: CPython leaves the owner visible while
`_Py_LoadAttr_StackRefSteal` may release it; paal drops the stackpointer below the owner first, since the helper's own
C stack ref keeps it visible to the GC for exactly as long as it is held.

`_rt.get_frame_stack(frame)` is a test hook returning a frame's visible stackref bits. `test_close_discipline.py`
frees a victim with one close and has a later close's `__del__` look for the victim's address on the jitted frame:
CALL, method CALL and a generic BINARY_OP, both tiers. All six failed before the fix; the interpreter shows none.


## pyqbe as a library

qbe's `err()` calls `exit()`, so its parser clears its per-function tables only on success. pyqbe raises instead, and
a failed function's blocks stayed defined: every later parse in the process failed ("multiple definitions of block
@start"). One compile error - a paal bug, say - would have disabled the JIT for good. `_parsefn` now starts from clean
tables. And pyqbe's state is module-global, so two concurrent compiles corrupted each other (found when a test
compiled on the main thread while the JIT thread was busy); `mir.backend.qbe_to_asm` now serializes them. Both have
tests, both of which fail without the fix.


## Code objects compare by value

The runtime kept compile metadata and failures in `WeakKeyDictionary`s keyed by code object. Code objects compare and
hash by value: the same source exec'd twice, or two dataclasses' generated `__init__` with the same fields, give
distinct but equal code objects sharing one entry. A fresh code equal to a compiled one was taken for a tier-up with
the other's feedback; each compile overwrote the other's metadata; the first to die deleted the entry the other still
used. Nothing dangled - the native code's own pins live in `co_extra`, keyed by identity - but lookups, tier-up
decisions and inlining's callee feedback were wrong. `runtime.CodeMap` is an identity-keyed weak map.


## The optimizing tier on arm64

The cross-arch test compiled the baseline corpus for both arches; the optimizing tier's output - attribute and method
caches, inlined bodies, loop carry, now cached globals and direct calls - was never compiled for arm64 anywhere.
`test_cross_arch_opto.py` warms every bench workload natively to record real feedback, redoes each optimized compile
for arm64 and amd64 from it, and checks that the corpus exercises each optimization. It found nothing wrong with
arm64 - and found the code-identity bug above.


## Tests and tooling

- **`testing.jit_session()`**: install in the test *body*. A fixture that installs runs before pytest's own
  setup and reporting machinery, and at `threshold=1` each pytest internal queued a ~0.25 s compile ahead of the code
  under test: 45 s per test instead of 8. `test_attr_cache` was converted. (Putting tier-ups at the front of the
  compile queue was tried and reverted: a caller's tier-up then overtakes its callees' first compiles, and inlining
  needs the callee's recorded feedback.)
- **`testing.drive_to_optimized()`**: call a function until its optimized compile is attached.


## Next

- **The rest of the call cost.** 58 ns against 30: the hook's dispatch, two recursion checks, frame teardown in C.
  `paal_call_py` can call a READY callee's native entry itself.
- **Builtin calls.** `abs(i)` costs 61 ns from jitted code against the interpreter's 22: the argument-array
  conversion and vectorcall dispatch. CPython's `CALL_BUILTIN_O` / `_FAST` and `CALL_METHOD_DESCRIPTOR_*` call the C
  function directly.
- **Inlining calls with arguments** (`v.dot(W)`): the callee's reads of a non-`self` argument need their own type
  guards, from the callee's feedback.

- **An open flake.** `test_exceptions.py::test_deopt_inside_a_handler_reraises_in_the_interpreter` failed twice in
  about twenty parallel full-suite runs, both right after the method-load change, and never since: not in isolation,
  not 40 times concurrently, not in twelve further full runs. Its failure output was lost to a filter; the next
  occurrence needs capturing.

`make check` clean. JIT suite (`make test-fast`): 496 passed.
