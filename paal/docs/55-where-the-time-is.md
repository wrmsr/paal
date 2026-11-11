# 55. Where the time is

*2026-11-11, evening. Follows doc 54, which ended with the real request at 0.88× the interpreter and three levers
named from a census of the generated code: shrink the hot paths of LOAD_ATTR, LOAD_GLOBAL and CALL. This log starts
by measuring instead - a sampled profile of the settled server - and the measurement moves the work: the generated
code is a quarter of the time. The rest is what it asks the runtime to do.*

## The profile

gdb as a sampler: the settled workload under `ITIMER_PROF`, gdb stopping on each SIGPROF and recording the stack -
names for C frames, "jit" for a pc in generated code (which ends the unwind: the generated code has no CFI), and a
map of entry addresses to attribute those. Three thousand samples:

| where                                                        | share |
|--------------------------------------------------------------|------:|
| generated code                                               | 26.1% |
| other CPython (builtins doing their work: a long flat tail)  | 18.7% |
| allocation and deallocation                                  |  9.3% |
| system calls (the socket I/O of the workload)                |  8.7% |
| paal's call and frame helpers                                |  7.1% |
| refcount operations in C                                     |  5.5% |
| CPython's frame and call protocol                            |  4.6% |
| thread-state lookups (`__tls_get_addr`: libpython is shared) |  3.5% |
| attribute machinery                                          |  3.1% |
| call dispatch and argument parsing                           |  2.7% |
| dict operations                                              |  2.5% |
| a mutex spin (`sched_yield`)                                 |  1.7% |
| isinstance / subclass checks                                 |  1.2% |

Doc 54's census counted instructions emitted; this counts time spent, and three quarters of it is not in the
instructions emitted. Grouped by the C function the generated code called (the frame under "jit", inclusive):
`paal_call_py`, the general call, 25.8% - 16.1% of it inside the callees' own work, most of that the workload's
socket calls - then `_Py_LoadAttr_StackRefSteal` 3.3% (method-form attribute loads no cache took), a known call's
frame run 3.2%, `paal_isinstance_abc` 3.2%, `paal_getattr` 3.0%, `paal_call_kw_py` 2.8%, `paal_for_iter` 2.3% (a
generator's body, interpreted). A list of two- and three-percent items, each a runtime service some bytecode still
asks for the slow way. The work below is that list, from the top.

One row is not the request's at all. The 1.7% in `sched_yield` is the compile threads, idle: each waited for work
with `stop.wait(0.01)`, an Event's timed wait takes its lock by spinning first - forty `sched_yield` calls on this
build - and four threads did that a hundred times a second. A plain `time.sleep(0.01)` waits as long and spins not
at all.

## A cache that held four classes

`isinstance(x, C)` with a plain class answers "no" inline from a table of types whose `__class__` is object's own
(docs/50): PyObject_IsInstance only says no after looking `inst.__class__` up as an attribute, and the table is what
lets the generated code skip that. Its index was `(type >> 4) & 255`. Type objects of one size class sit a fixed
stride apart - 1024 bytes for an ordinary class - so those eight bits take four values: the 68 classes of the
server shared four slots and evicted one another on every negative answer, each eviction a full
`PyObject_IsInstance` (the 1.9% under `paal_isinstance_abc → paal_isinstance → object_isinstance →
PyObject_GetOptionalAttr`). The index is now a multiplicative hash of the address, over 1024 entries; the 68 classes
take 68 slots. A test makes 64 classes in a row and asks that most stay remembered together.

## The general call, site by site

The generic-op census (docs/54) now counts the general call too: 386 CALLs and 38 CALL_KWs a request went through
`paal_call_py` - most of the request's calls, where doc 54 had assumed most were known. By callee:

- **Parameters left to their defaults.** The known-call plan (docs/54) required the arguments to be exactly the
  parameters. This code base's helpers all end in `msg=None` - `check.equal(a, b)`, `check.not_in(v, c)` - so none
  of their calls were known; each went through the general helper, the bound-method unpack and `paal_bind_args`. A
  known call may now leave trailing parameters to their defaults: the function and its code are guarded as before,
  and `paal_call_known_defaults` reads the self slot and fills the rest from `__defaults__` at the call, as ceval's
  `initialize_locals` does - read then, so a replaced tuple is honoured, and one too short is the general call's
  TypeError. The same entry takes an exact plan whose self slot turns out the other way (a function called with
  one default left has the argument count of a method called exactly).
- **Builtin classes whose call is one C step.** `type(x)` (CPython's CALL_TYPE_1), `bool(x)`, `weakref.ref(x)` and a
  weakref called - `ref()` was inline only inside an inlined body (docs/53) - are planned from the recorded callee
  and guarded by the class's identity: the argument's type; `PyObject_IsTrue`; `PyWeakref_NewRef`, without the
  argument tuple and the two parses of it that `type_call` makes; `PyWeakref_GetRef`.
- **`super().__init__()` reaching `object.__init__`.** Doc 54 resolved the lookup to the pinned slot wrapper; the
  CALL then went through the general helper, a tuple, `wrapperdescr_call` and `wrap_init` to reach `object_init`,
  which accepts a bare self and returns. Where the lookup's plan names `object.__init__` and the CALL passes
  nothing, the call is planned away: guard the callable is that wrapper, push None.

386 general calls a request became 240. What remains is flat: the pipeline's megamorphic handler calls
(`self._handler.inbound(self, msg)`, twelve a request), constructors of C types, and calls in the functions too
big to recompile once their callees are known (docs/54's compile-speed limit).

## A returned frame's teardown

Every native call ended in `_PyEval_FrameClearAndPop`: `clear_thread_frame`, `_PyFrame_ClearExceptCode`,
`_PyFrame_ClearLocals`, `_PyThreadState_PopFrame` - four calls deep in libpython, for a loop over the locals and
three stores. `paal_rt_run_native` now carries that transcribed inline for the frame every native call ends with
(owned by the thread, no frame object made for it); a frame with a frame object - it may outlive the call - is
still CPython's to clear.

## A property's getter, called

A property whose getter the inliner does not take (too big, impure, a weakref dance) was read through the generic
path: `PyObject_GetAttr`, the type lookup, `property_descr_get`, a vectorcall, `_PyEval_Vector`, the eval hook, a
code-state lookup - then the getter. CPython's LOAD_ATTR_PROPERTY is what the optimizing tier does now: the
receiver type's version pins the property (a data descriptor: no instance shadows it) and the property pins its
getter; `paal_call_getter` pushes the getter's frame with the receiver moved in as self and runs it through the
pinned code state, or - the getter's `__code__` replaced - makes the ordinary call. The first version built a call
window in place and needed a stack slot above the receiver, which `return self.prop` does not have; the helper
takes the receiver's slot alone.

## A tuple of classes

The table's index fixed, the profile still had 1.5% under the same `object_isinstance`. A breakpoint on the full
check, set once the server had settled, named its callers: `isinstance(msg, (A, B, C))`. A tuple is not a plain
class, so the inline paths did not apply, and PyObject_IsInstance walks it item by item - each miss an
`inst.__class__` attribute lookup, three or four a call. `paal_isinstance` now answers a tuple as
`object_recursive_isinstance` does, in order: an item that is the instance's type or a plain base of it is a yes; a
plain class it does not derive from is a no at once when the instance's type is in the table. The first item that
is anything else - an ABC, a nested tuple, a union - or a type the table does not know hands the whole check to
PyObject_IsInstance; nothing skipped had a side effect. A tuple's "no" remembers the type as a plain class's does,
and the type `type` itself is remembered (a class as the instance: its `__class__` is found on the metatype, where
object's descriptor is a data descriptor and wins).

What stays slow is the ABC: `_abc_instancecheck`, a hundred-odd nanoseconds of weak-set lookups, 0.9% of the
request. Its answers are cacheable exactly as CPython caches them - positive for good, negative until the next
`register` - except for `ABCMeta._abc_caches_clear()` and `_abc_registry_clear()`, the testing hooks, which no
counter records. A cache that those two calls would leave stale is a semantic caveat, and not one to add unasked.

## What a class hands back

With the uncached method-form load counted too, the census found 172 generic LOAD_ATTRs a request, and a
classification of each site by what its recorded receiver would find. The largest group that is not polymorphism:
a class as the receiver. `object.__setattr__(self, 'x', v)` in every frozen dataclass's `__init__` (the slot
wrapper read off `object`, 23 a request), `Messages.Error(...)` (a nested class, 13), a classmethod on a class
whose metaclass is ABCMeta (13). The class-receiver plan (docs/54) took functions, staticmethods and classmethods
on classes whose metaclass is exactly `type`. It now takes whatever the class lookup hands back as it stands - a
nested class, a slot wrapper, a C method: descriptors that return themselves for no instance, or no descriptors -
and another metaclass, when that metaclass resolves attributes as `type` does and has nothing of the name in its
MRO: its version is guarded too, CPython's LOAD_ATTR_CLASS_WITH_METACLASS_CHECK.

The same classification showed the property reads still generic after the getter-call plan: the sites a splice had
stormed at (a getter sent down its cold tail by a dead weakref) were despecialized, and the new plan had inherited
that exclusion. A call has no deopt of its own; those sites take it now.

## Watched globals

Doc 54's census had LOAD_GLOBAL at 94 instructions a site on the hot path, 1377 sites, the largest single thing in
the generated code. The cell (docs/42) re-proves on every read what rarely changes: load the frame's globals,
check the dict is exact and shared, load its keys, compare their version, load the entry, compare its version,
load the value, test it, and take a reference by the full try-incref-compare protocol.

CPython's own optimizer turns globals into constants with a dict watcher: a callback the dict calls, under its
critical section, *before* every change. The cell gains a word for that - the value itself, written under both
dicts' critical sections, zeroed by the watcher before the name's value changes in the dict it was found in (or
appears in the globals that shadowed a builtin), before the dict is cleared, cloned over or deallocated. A hit is
one load. The word's two low bits carry what the value was when the cell filled:

- **immortal** (None, a small int, an interned str): the word is the stackref; pushed as it stands.
- **deferred refcounting** (a module-level function, a class, a module): pushed tagged, no refcount - what
  `_Py_TryIncrefCompareStackRef` makes of such a value, after the test it makes: the object's deferred bit, read at
  the push. A reader that loaded the word just before the watcher zeroed it holds what the name held a moment ago,
  and a deferred object is freed only by a collection, which stops the world at a safepoint the reader has not
  reached.
- **anything else**, borrowed: the reader takes its reference by try-incref-compare against the cell word itself.
  The watcher zeroes the word before the dict lets go of the object, so an increment that still finds the word
  unchanged was taken while the dict held it.

The deferred bit is read at every push, not trusted from the fill, because there is one place CPython clears it on
a live object: the collections of interpreter shutdown, so that everything is freed promptly. A cell that trusted
the fill would, after that collection, push an unowned reference to an object that a `del` could now free under
it. The first design closed this with an atexit hook that emptied the cells; `atexit._clear()` exists. Reading the
bit - one byte of an object the next instruction usually touches anyway - depends on nothing.

Three things had to be true around the word:

- *Which dicts.* A cell is registered under the dicts it was filled from, so the code reading it must be running
  with those. The runtime already finds the functions of a code object to choose each LOAD_GLOBAL's form
  (docs/54); it now hands the compile the pair of dicts they share, and the function checks its frame's against
  them on entry. A frame with others - a code object backing functions of two modules - resumes in the interpreter
  from its first instruction, and a code that keeps arriving so storms and is recompiled without the premise. An
  inlined body names its own function's dicts, pinned by the plan.
- *Whose memory.* The watcher writes the cells; a cell block freed with its compile while the dict lives on would
  be written after free. The block is the runtime's own allocation, released - out of the registry, then freed -
  when the compile's metadata goes.
- *A name that keeps changing.* Every change costs the watcher a lookup and the next reads a refill. Past eight
  changes the name is left to the versioned cell, which is still there, cold, behind the watched word - a changed
  value never invalidates it - so a counter in a global costs what it did.

The versioned path stays as the fallback of every site: the watched word empty (refilled first, a throttled call
that runs no Python), the deferred bit gone, the object replaced under the increment. Nothing deopts on a miss.

## The other side of the hot test

The inline refcount (docs/53) is one fused test - this thread's object, a count the inline path may change alone -
and a store; "every other case" was one call into CPython. One of the other cases is not rare at all: the immortal
object. None, True, a small int, an interned str are what values very often are, an immortal is owned by no
thread, and so every such incref and decref - a thousand a request, by the profile's `Py_IncRef` / `Py_DecRef`
samples - took the call, which looked at the count and returned. The count is already in a register when the hot
test fails: the expansion now compares it with the immortal value there and does nothing, and what is left of the
slow side - another thread's object, the last reference - is laid out with the cold blocks, where a call that
runs a deallocation does not mind being. The try-incref-compare of an attribute or global read does the same:
`_Py_TryIncrefFast`'s first case, inline.

## super() with many selfs

Doc 54 resolved `super().method` to a pinned method where self stayed one type. A base class's `__init__` is
exactly where it does not - every subclass's instances come through it - and those lookups went to the generic
helper, which did what the unspecialized bytecode does: call `super` (whose zero-argument form introspects the
frame for the class cell and the first argument), then run the attribute protocol on the object it made. Half a
microsecond a lookup, eight a request, 1.1% of the time. When `super` is the builtin and the class a class, the
helper now makes CPython's own direct lookup - `_PySuper_Lookup`, what LOAD_SUPER_ATTR_ATTR calls: the same MRO
walk from the same two values, the same binding of what it finds, no super object.

## A callable in an attribute

`self._clock()`, `self.__next_out_ref()`: a LOAD_ATTR in the method form whose attribute is an instance value - a
function, a weakref, a bound method kept in a slot - not a method on the type. CPython reads it as
LOAD_ATTR_INSTANCE_VALUE whatever the form (the method form pushes a NULL beside the value). The method cache plans
only what it finds on the type, the attribute cache only looked at the attribute form, and so these - eleven a
request - went to the generic lookup. They are planned as the attribute form's instance values are, in a table of
their own (the loop and inline analyses take an attribute-cache site to push one value). With that the read can
also be elided under `except AttributeError: pass` when the slot is empty - `try: a = self._lower_ref()` with the
attribute not set yet, two real raises a request.

## What it cost to compile

Run time was measured at every step; compile time only at the end, and it had moved the wrong way. Settling the
server, the optimizing compiles' own seconds summed to 147 at the block's start and 178 after the three commits,
the machine code from 3.0 MB to 3.6 MB: +10% from the watched globals - every LOAD_GLOBAL site had kept its whole
versioned path, ten blocks, cold behind the watched word - and +7% from the refcount's other side, two blocks an
operation. The hot paths had shrunk; the total had grown, and docs/54 had already named compile time as what keeps
the largest functions from recompiling.

The versioned path behind a watched word runs for a name that left the watch and almost never otherwise, so at an
ordinary site it is now a call: the slow path's helper reads the versioned words itself - the same guards, in C -
before it refills and looks up. A global that keeps changing reads about 6 ns dearer than it did inline, and every
site is ten blocks smaller than it was before any of this. Measured again: 156 compile seconds and 3.1 MB, +6% and
+4% on the block's start where it had been +21% and +19%, the request's time unchanged (345 against 346 µs under
load, inside the noise). What remains of the increase is the refcount's two blocks an operation, which bought
4.7%. The form machinery of docs/54 (one of module / builtin
per site, the other a deopt) remains where there is no watch: an interpreter with no dict watcher id to spare, a
carried loop region. An inlined body keeps its versioned path inline, since its miss is a deopt of the whole call.

And one peephole while reading the emitted code for this: the backend fuses a compare into the jump that consumes
it only when nothing flag-setting sits between them, and the lowering often computes something in between (a slot
address, the next guard's operand), so the compare was materialized - `cmp; setcc; movzx; ...; cmp $0; jcc`. A pass
over the expanded MIR moves each compare whose only use is its block's branch down to the branch.

## Where the block ends

The real request (`bench_real http_ping`, settled, alone on the machine; best and median of fifteen rounds of
20,000 requests):

| state                                                        | µs/request (best / median) | vs interpreter |
|--------------------------------------------------------------|---------------------------:|---------------:|
| the interpreter                                              |            441.8 / 444.0   |                |
| block start (docs/54's end)                                  |            394.3 / 395.0   |         0.89×  |
| after the first three commits                                |            339.0 / 340.4   |         0.77×  |
| the last commit (twenty rounds; a second run: 324.1 / 333.7) |            327.3 / 330.3   |         0.74×  |

Step by step, each measured against the commit before it under identical load (two runs of each side at once, the
machine otherwise idle; medians): the general call's sites, isinstance's table, the property call and the frame
teardown 403 → 381; watched globals, class receivers and the tuple of classes 378 → 364; the refcount's other
side and the direct super lookup 365 → 347. Between those pairs the single measurements moved by about 1.5%, which
is why nothing here was judged on one run.

The game suite (opto / interpreter, lower is better), before → after: nbody 0.36 → 0.37, fannkuch 0.86 → 0.88
(both noise), spectral_norm 0.58 → 0.49, binary_trees 0.88 → 0.67, fasta 0.99 → 0.89, mandelbrot 0.07, ray_dc
0.30 → 0.28, ray_nt 0.23 → 0.22, records 0.79 → 0.57, scheduler 0.92 → 0.86.

The census, per request: general CALLs 386 → 225, generic LOAD_ATTRs (uncached method-form loads now counted)
172 → 92.

The profile again, on the last commit (shares of a total that is 14% smaller, so an equal share is 14% less time):
generated code 26.1% → 26.3%; the general call 25.8% → 24.4%, two thirds of it inside the callees - the socket
calls; `paal_isinstance_abc` 3.2% → 1.2% (the ABCs alone); `_Py_LoadAttr_StackRefSteal` 3.3% → 2.6%;
`paal_getattr` 3.0% → 2.3%; the super lookup 1.1% → 0.6%; `Py_IncRef` and `Py_DecRef` called from generated code
0.9% → gone from the list. No sample in the watch's refill or its watcher.

What the profile says is left, none of it more than a percent or two: the megamorphic handler calls
(`self._handler.inbound(self, msg)` and its kin - a per-site call cache would take them); keyword calls (38 a
request, bound by name at run time); a generator's body, interpreted (2.4%); a dozen real raises a request
(absent attributes on receivers of several types, `d[k]` under `except KeyError`, handlers with bodies); the ABC
`isinstance` (0.9%, held back for the caveat above); C getset descriptors; module attribute cells, which could
join the watch; and the calls inside the largest functions, which never recompile once their callees are known
(docs/54's cost gate) - a single late re-tier for those, when the queue is otherwise idle, is the cheapest of
these to try. Under all of it, allocation and deallocation at 9% and the socket system calls
at 9% are the program's own.

The method is the finding. Doc 54 ended by reading the generated code and concluding its hot paths were the
problem; they were a quarter of it. Every change in this log came from a sample that named a C function, a census
line that named a site, or a breakpoint that named an argument - and two of the larger ones (a hash that used four
slots, a tuple walked the slow way) were not optimizations at all, only things that had never been looked at
while running.
