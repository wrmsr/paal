# 52 — the attribute forms of the real program

The rest of the chunk that began with doc 51's hang. Doc 50 classified the ten reads of `_inbound`; this entry lands
the forms that were cheapest, in the order planned there, and one that was not on the list but fell out of the first:

1. an instance value shadowing a class default (`_state: State = State.NEW`), the specializer's `shadow` case;
2. a class constant read through the instance (`_invalidated`, `_FORBIDDEN_INBOUND_TYPES`), CPython's
   LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES - and then, better for the real program, the class default as the answer when
   the instance's slot is empty;
3. the plain-form method read fused with its PUSH_NULL (`check.not_none(x)` on an import-bound instance);
4. a method call that leaves a parameter to its default, which turned out to deopt on every call;
5. a class receiver (`IoPipeline.State`, `.READY`, `IoPipelineMessages.MustPropagate`), CPython's LOAD_ATTR_CLASS.

All of them are the planner (`paal/_rt/rt.cc`) answering a question the lowering already knew how to guard; the
lowerings are small. Measured on the HTTP server with the miss counter (`PAAL_DIAG=attr_misses`, `bench_real
picture`): 26M generic LOAD_ATTR misses a minute at 112 sites before this chunk, 13.4M at 124 sites after the first
three forms, 8.6M at 122 after all five. Of doc 50's ten reads of `_inbound`, the class constant, the shadowed
default, the two class receivers and the enum member no longer appear; what leads the list now is the `_pipeline`
property (three sites, 2.5M), `state` on the pipeline it returns (another property), and `_p`, `ref`, `inbound`,
`outbound` - reads the planner still refuses, receivers it has not seen, or properties: form 3, the getter as an
inlinable body, is the next shape.

## Shadowed class defaults

`plan_instance_attr` refused any site whose name resolved on the type - "a class attribute (descriptor or plain): not
the instance-value shape". CPython is finer: a class attribute that is not a data descriptor (no `__set__`) loses to
an instance value of the name, so when the instances' shared keys hold the name the read is LOAD_ATTR_INSTANCE_VALUE,
and the value slot being set is the guard - an instance without the attribute misses to the generic path, which finds
the default. The planner now classifies as `classify_descriptor` does: a data descriptor refuses; a mutable descriptor
type - CPython's MUTABLE, which it refuses outright - is admitted with one more guard, the default's own type at its
version, read off the object at each hit. That is the enum-member default (`State.NEW`: an enum class is a heap type,
so mutable) that your `_state` field has, and which CPython never specializes.

The same classification gives the empty slot a better answer than the generic path. When the default is a plain value
(no `__get__`), it *is* what the read returns for an instance that never set the attribute, so the lowering pushes it
- pinned by the metadata, its place on the type pinned by the version guard - instead of leaving. `_invalidated =
False` is set on the few instances that invalidate and read on every one: one cache serves both kinds. CPython has no
combined form; the instance-value cache misses there for every instance without the attribute, and its class-value
form stops hitting for everyone once any instance gains the key.

## Class constants through the instance

The other shape doc 50 counted: a name that resolves on the type to a non-descriptor and that no instance shadows.
`plan_class_value` plans it with the method cache's guards (type version, inline values valid, shared keys at the
version taken with the name absent) and a hit pushes a new reference to the pinned value. CPython requires the value
to have a deferred refcount in the free-threaded build and so never caches a frozenset or a bool through `self`; an
owned reference costs one local increment and has no such limit.

## The plain-form method read, fused

`check.not_none(x)` compiles to `LOAD_ATTR not_none` in the *plain* form, `PUSH_NULL`, the argument, `CALL 1`:
CPython's compiler assumes an import-bound name is a module and never emits the method form for it (doc 50). The
generic read allocated a bound method per call, and the CALL's inline plan then guarded that bound method. Now a
plain-form read immediately followed by `PUSH_NULL` is planned exactly as the method form is (`plan_instance_method`:
the function on the type, no instance shadowing it), lowered as the method cache - a hit pushes (func, self) - with
the method-form lookup as its miss, which also pushes the pair; the `PUSH_NULL` lowers to nothing, and the CALL that
consumes the pair gets the method plan: `check.not_none` is spliced in with no bound method made. A site records its
`fused_nulls` in the metadata. The inliner's search for the consuming CALL skips the fused `PUSH_NULL`.

The first version fused every plain read followed by `PUSH_NULL`, and the test suite deadlocked on it: a sequential
run of the inlining modules hung after three failures, the stuck test waiting on `shutdown()`. `threading.Condition`'s
`__exit__` is `return self._lock.__exit__(*args)` - a plain read, `PUSH_NULL`, then CALL_FUNCTION_EX, whose second
slot is not a self slot: the fused pair lost its receiver, `__exit__` ran on the exception type instead of the lock,
and the lock stayed held. Fusion now requires that a CALL consumes the pair (the inliner's own search, `consuming_call`),
and the shape is a test. The xdist runs had shown it only as a worker's internal error; the sequential run named it.

## Methods with defaults

Testing the fused shape against the method form showed a pre-existing cost: `c.f(x)` with `def f(self, x, msg=None)`
deopted on every call. The method plan required the call to pass exactly the callee's positional parameters, so the
CALL kept the plan made from its feedback - a *bound* function-call plan, whose guard expects a bound-method object -
while the method cache pushes (func, self); the guard never hit, and inside a carried loop a miss is a deopt. Method
plans now bind defaults the way function-call plans do (docs/50): `__defaults__` read at the call - it can be rebound
on the function with no change to the type's version - and checked long enough. One deopt per hundred calls, from
one.

## Class receivers

`IoPipeline.State.READY`, `IoPipelineMessages.MustPropagate`: the receiver is the class itself, which feedback could
not say - it recorded the receiver's type, `type` or an enum's metaclass. A LOAD_ATTR site's feedback word now records
a receiver that is a class as the class itself, tagged (`CLASS_RECEIVER_BIT`), so the planner sees the one class the
site reads from; two classes, or a class and an instance, read as polymorphic. `plan_class_attr` is CPython's
LOAD_ATTR_CLASS with the metaclass check: the metaclass resolves names as `type` does and has no data descriptor of
the name; the attribute is a function (read on its class, a function is itself) or a non-descriptor; the guards are
the receiver being a type (its type's flags, read before anything type-specific is) at the version, the metaclass at
its version when mutable, and - past CPython again - the value's own type at its version when that is mutable: an enum
member, a nested enum class.

## Properties

The form that leads the miss list after all of the above - `_pipeline` three times, `_p`, `ref`, `state` - is the
property. CPython's LOAD_ATTR_PROPERTY pushes a frame for the getter; here the getter's body is spliced at the read,
with the machinery a call's body uses: `property_plan` builds an inline plan for the plain-form LOAD_ATTR whose name is
a plain `property` with a plain-function getter of one parameter on a type that resolves attributes as `object` does;
the receiver type's version guards the property's place on it (a data descriptor: no instance shadows it) and so the
getter; when the body reads globals, the guard compares the getter's with the frame's, as a call's does. The body is
specialized from the getter's own feedback and admitted only pure, exactly like a call's; the owner becomes its one
local, an owned dup in the scratch frame; its deopt is the read's - the owner untouched in its slot, the interpreter
re-runs the LOAD_ATTR, so a raise inside the getter carries the getter's frame. `properties` in the metadata lists
the sites.

What it covers today is the getter that is pure in the inliner's sense: `return self._state`, arithmetic on fields.
For `_state` to be a planned read inside the body, the shadowed-default form had to reach bodies too: a body's planned
read may now pin a class default (the plan's `pins`, kept alive with its code objects by the caller's metadata) and
guards the default's type version as the caller's own cache does; an empty slot inside a body is the inline deopt, not
the fallback. With that, `IoPipeline.state` - 20 reads a request - is spliced where it is read.
The real program's `_pipeline` and `_p` are `return check.not_none(self.__pipeline_ref())` - a call on a weakref (a C
call, which no body may make) and the plain-form method read, which inside a body is still the generic getattr -
and `ref` branches over two weakref calls. `state` (20 reads a request) is covered; the other 110 a request wait on
two things: the fused method read inside bodies (the body-level analog of this entry's third item: a method cache
entry per body site, the nested CALL as a method plan), and a class of C calls a body may make without losing its
purity - a weakref's call is `PyWeakref_GetRef`, no Python. Both are the next chunk's first items.

## Numbers

The settled survey of the HTTP server on the committed state, before the property form: at 300 seconds the queue is
still busy (369 compiles), 539-564 µs a request against the interpreter's 490 (doc 50: 570 at two minutes, 725
unsettled), and 298 generic LOAD_ATTR reads a request at 131 sites, by name `_pipeline` 54, `_p` 22, `state` 20, `ref`
17, `_next_out` 17. `bench real`'s harness gives up settling long before that and reports 1.72×: not a number to
quote until compile time comes down - a stdlib regex compile that a test touched at threshold 1 took the JIT thread
30 seconds for `sre_parse._parse` alone.

The whole-program suite (machine idle): nbody 0.37×, fannkuch 0.92×, spectral_norm 0.60×, binary_trees 1.00×, fasta
1.06×, mandelbrot 0.07×, ray_dc 0.44×, ray_nt 0.34×, records 0.89×, scheduler 1.11×. The glue spot check: attr_sum
0.70×, method_sum 0.48×, dict_get 0.75×, call_chain 0.37×, make_objects 0.75×, type_checks 0.71× - each at or a little
better than doc 50.

Gates on the final state: the full tree 2538 passed, 132 skipped, 8 xfailed, with `test_no_boxes_leak` the one
failure (below); the glue fuzzer 40 seeds clean; the inlining, attribute and call modules sequentially clean;
`make check` clean.

## What did not change, and what was seen

- `test_no_boxes_leak` (docs/48) fails on this machine today whatever the tree: at the committed tree before this
  work, rebuilt, and with the copy pass of doc 51 reverted; it passed in both full-tree runs under xdist. The windows
  grow by one to three thousand blocks per six thousand calls; the interpreter's stay flat; no compile runs inside
  them; `gc.collect` and a serviced eval breaker release nothing. Not from today's changes, and not understood. Its
  investigation is the next chunk's first item if it persists.
- The misses that remain are the impure getters above; `check.state(a and b)` at `_inbound` line 616 (1.1M a
  minute): the `and` branches before the CALL, so the pair's consumer is in another block and the search - one block,
  as the inliner's always was - does not fuse it, where following the pair across the branch would (both arms meet
  at the CALL with the pair below them); `inbound`/`outbound` on handlers of several classes (a two-way attribute
  cache would take them); and the method form on a class receiver (`cls._PendingMustEntry(...)`), which the
  class-receiver plan does not cover yet.
- Full-tree runs under xdist on this machine now show two or three load failures a run besides the allocation one:
  the comments tests on `records` and `scheduler` (a minute of compile each; the JIT-thread join times out under 48
  workers), `test_bench_real` (the request function never compiles in time) and once an exceptions test that found
  monitoring left on by a neighbour. Each passes alone. A sequential run of the inlining modules is part of the gate
  from now on: it is what named the fusion deadlock.
