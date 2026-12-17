# 46 — escape analysis for small records: a design note, with questions

This is a design note, not a dev log. Nothing here is implemented beyond the groundwork listed at the end. It is
written to be argued with: the questions in the last section need your answers before any of it is built.

## The goal

Glue code built from many tiny frozen dataclasses and NamedTuples, which are created, read and discarded within a few
calls:

```python
p = ray.origin.add(ray.direction.scale(t))   # two Vecs, both garbage a line later
n = p.sub(hit.center).scale(1.0 / hit.radius)
```

The goal is that such objects are never allocated. The compiler keeps their fields in registers, with floats unboxed,
and builds a real object only if one is ever needed. This is the JVM's escape analysis with scalar replacement.

The composition suite (doc 45) measures the gap. The ray tracer allocates about ten Vecs per pixel:

- ray_nt: 0.63× of the interpreter's time (NamedTuple fields read by index, doc 45);
- ray_dc: 0.79× (frozen dataclass `__init__` stores without the slot wrapper, doc 45).

Most of what remains is allocation, initialization, deallocation, and boxing the float fields.

## What paal already has that this builds on

- **Virtual values exist already.** An `_Unboxed` vstack entry is a value that exists only in a register, and
  `_materialize` boxes it when a real one is needed: before a deopt, a call, or a store. A virtual record is the same
  idea with fields: `_Virtual(type, fields)`, each field itself possibly `_Unboxed`.
- **Speculation with exact recovery.** An inlined body runs speculatively, and any miss re-runs the whole call in the
  interpreter (doc 29). A constructor that raises, as in validation, is just another miss: the interpreter re-runs the
  call, allocates, raises, and builds the traceback with `self` in the frame. Nothing needs faking.
- **Materialize wherever Python can run.** Loop carry keeps unboxed locals out of the frame, and it spills them
  whenever arbitrary Python could observe the frame: real calls, FOR_ITER's generic `__next__`, and the back-edge's
  pending work. The last of these was a gap until doc 45 (a signal handler saw stale locals). A virtual record must
  follow the same rule.
- **Known record layouts.** NamedTuple fields are read by index (doc 45), and frozen dataclass fields are inline
  values or slots (docs 39, 42).

## Where a virtual record must become real

Each of these is a *materialization point*. The record is allocated and its fields stored, and from then on it is an
ordinary object. It is never re-virtualized.

1. **Any deopt.** The interpreter needs real objects in the frame. That includes every guard miss and inline deopt.
2. **Any real call** while the record is live, and not only calls it is passed to. A callee can read the caller's
   frame (`sys._getframe(1).f_locals`), so a virtual in a local is observable.
3. **Stores into the heap:** an attribute, a container item, a global, a cell, a closure.
4. **Return or yield** out of the outermost compiled function.
5. **Identity:** `id()`, `is` against anything but another virtual from the same allocation site, weak references,
   and `gc.get_referrers()`/`get_objects()`. All but the first two need a real call, which item 2 already covers.
6. **Safepoints where Python can run:** the back-edge's pending work (signal handlers get the frame) and finalizers
   triggered by a decref inside the region.

Items 1, 2 and 6 confine virtual records to the *pure* regions paal already reasons about: an inlined body, a carried
loop, a straight-line stretch between calls. That is where tiny records live anyway: `v.add(w).scale(k).dot(n)` inlines
to arithmetic, provided the constructor can be inlined too.

## Phases

1. **Constructor recognition.** The compiler learns that `Vec(x, y, z)` builds a record with fields `(x, y, z)`. For a
   NamedTuple, `__new__` is `lambda _cls, x, y, z: _tuple_new(_cls, (x, y, z))` with `_tuple_new` being
   `tuple.__new__`; it can be checked structurally. For a frozen dataclass, the generated `__init__` is a sequence of
   `object.__setattr__(self, name, arg)` calls, optionally followed by `__post_init__`. First payoff, still allocating:
   construct directly, skipping the generic type call, the Python `__new__` frame and the intermediate tuple.
2. **Allocating constructors in inlined bodies.** Today an inlined body must be pure, so `v.add(w)` is never inlined:
   it allocates. Allocation is not observable except through the identity APIs above, so a body whose only effect is
   allocating a fresh record could still be inlined. A deopt after the allocation re-runs the call, and the first object
   is simply freed. This is the "minorly deferring freeing" you allowed. Real records still, but no call per method.
3. **Virtual records inside one compiled function.** `_Virtual` vstack entries. Field reads become register moves, the
   fields stay unboxed, and the record is materialized at the points above. Two virtual records compared with `is` from
   different allocation sites are known to differ. A generated `__eq__` on two virtuals compares their fields, and
   `__hash__` hashes them as the generated method would.
4. **Virtual records in loop-carried state.** For example, an accumulator `acc = acc.plus(m)` over a frozen Money.
   This is rarer; it would use the carry machinery's flush points.

Phase 1 helps on its own. Phase 2 is likely the biggest single win for ray-tracer-shaped code. Phase 3 is the real
escape analysis.

## Questions for you

1. **Is allocation observable?** I propose not, apart from the identity APIs, which materialize. Then
   `gc.get_objects()`, `sys.getallocatedblocks()` and `tracemalloc` see fewer objects under the JIT, as they already do
   for the ints it keeps unboxed. Acceptable in full-fidelity mode?
2. **`__del__` and weak references on records.** Frozen dataclasses usually have neither, but `slots=True` and
   `weakref_slot=True` exist. I propose refusing to virtualize any class that defines `__del__` or supports weak
   references. Agreed?
3. **Which constructors count.** NamedTuples from `typing`/`collections` and `@dataclass(frozen=True)` with the
   generated `__init__`, recognized structurally rather than by name. Should non-frozen dataclasses count when
   the instance never escapes? Mutation of a virtual is just a field update, but `__setattr__` overrides and
   `__slots__` variants multiply the cases.
4. **`__post_init__` validation.** A raising `__post_init__` deopts and the interpreter re-runs the call (exact).
   A `__post_init__` that only reads fields and raises could be inlined. One that calls helpers would make the
   constructor impure, and the record would be allocated. Is that the right line?
5. **`dataclasses.replace`.** It is everywhere in frozen-dataclass code and reflective (`fields()`, `getattr`).
   Recognizing it as an intrinsic, building a new record from the old one's fields plus the changes, keeps it exact for
   classes with the generated `__init__`. Worth it, or out of scope?
6. **Debuggers.** pdb, sys.monitoring and `locals()` already force the interpreter, where everything is real.
   Profilers sampling from a signal handler get the frame. After doc 45's fix they see real locals at back-edges, but a
   sampled frame mid-region could still hold a virtual in a register that no local names. That matches how paal treats
   unboxed ints today. Fine?
7. **Fudge modes, later.** For example, skipping materialization at signal-handler safepoints, or treating identity
   as unobservable. You said full fidelity stays the default and deopt must always work. Agreed, and I would keep fudge
   modes off the table until phase 3 exists and we can measure what they would buy.

## Groundwork so far (doc 45)

- **NamedTuple fields read by index**, at a caller's LOAD_ATTR and inside inlined methods: the compiler knows a
  NamedTuple's fields.
- **Frozen dataclass stores:** `object.__setattr__` calls `PyObject_GenericSetAttr` directly.
- **The spill discipline completed:** the back-edge's pending work now sees real locals. Virtual records would rely
  on exactly this rule.
- **Phase 1, constructor recognition, is done** for NamedTuples and for dataclasses without `__post_init__`, frozen or
  not, slotted or not. Both are recognized by structure, so a hand-written `__init__` of the same shape counts too.
  Construction skips the type call, the Python frame and each setattr: ray_nt 0.31×, ray_dc 0.40×, make_objects 0.72×.
  CALL-site feedback records the class a site calls, which is the allocation-site knowledge phase 3 needs.
