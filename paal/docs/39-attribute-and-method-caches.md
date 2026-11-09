# 39 — attribute and method caches for ordinary classes, refcount virtualization, and a pre-existing overflow

Doc 38 named attribute reads and method calls on ordinary instances as the biggest remaining glue costs. Both now
follow CPython's own specialized forms, guard for guard. Along the way, the JIT's heavier test load turned up a stack
and heap overflow in the call helper that predates all of this. Refcount virtualization took its next real step. The
glue suite, as opto time divided by ceval time (lower is better; below 1.00× beats the interpreter):

| workload    | doc 37 | doc 38 | now   |
|-------------|--------|--------|-------|
| attr_sum    | 3.92×  | 2.65×  | 1.48× |
| method_sum  | 6.50×  | 4.01×  | 1.01× |
| filter_map  | 9.62×  | 6.33×  | 2.37× |
| slots_dot   | 3.64×  | 2.67×  | 2.48× |
| bimorphic   | 4.67×  | 3.12×  | 2.89× |
| dict_get    | 3.44×  | 2.61×  | 2.47× |
| call_chain  | 4.51×  | 2.27×  | 2.45× |

A correction to the record: commit 888e371's message originally said method_sum reached 0.54×. That was one run, and
repeated runs, both of that commit and of later ones, give 1.01–1.08×. The message was amended. call_chain's move from
2.27× to 2.45× is within its run-to-run spread; nothing here touches calls.

**Erratum (doc 40):** the 0.54× was right, and the "correction" was wrong. The bench timed the JIT columns right after a
wait that sleeps, while the CPU was still clocked down (a frequency governor ramping up), and that one run happened to
land after the ramp. Measured at steady state, method_sum is 0.53×. Every JIT column in this table and in doc 38
overstates steady-state time; doc 40 has the re-measured scoreboard.


## Attribute reads on ordinary instances: LOAD_ATTR_INSTANCE_VALUE

The attribute form of `LOAD_ATTR` was profiled for the receiver type, but on an ordinary (managed-dict) class it always
ran the generic `PyObject_GetAttr`. When the receiver stayed one type, the opto tier now emits CPython's
`LOAD_ATTR_INSTANCE_VALUE`.

**Planning** (`_rt.plan_instance_attr`) repeats specialize.c's `ABSENT` analysis against the real type:

- `tp_getattro` is the generic getattr;
- the type has inline values;
- the name is in no class of the MRO, so no descriptor can intervene;
- the name has an index in the type's shared keys.

The shared-keys lookup isn't exported, so `_rt` scans the keys under `dk_mutex`, as the internal function does. The
type version is read before and after the lookup and must not have moved.

**The generated guards** are CPython's own:

1. `Py_TYPE(owner)->tp_version_tag` equals the planned version. Versions are unique per type state, so this also pins
   `tp_basicsize`, which locates the inline values.
2. The instance's inline values are still `valid`; they stop being valid once the instance has given them up for a
   real dict.
3. The value slot is non-NULL, i.e. the attribute is set.
4. A new reference is taken through a new runtime op, `SrTryNewCompare`, which is
   `_Py_TryIncrefCompareStackRef`:
   - deferred, immortal or owned-by-this-thread values are handled inline;
   - the shared case is a C helper: an atomic increment, then a re-check that the slot still holds the value;
   - if another thread replaced the value in between, the op yields 0 and the read misses.

Any miss falls back to the generic getattr. MIR gained `Phi` for this op's diamonds, the first expansion whose arms
compute one value differently.

`tests/test_attr_cache.py` exercises every way a guard must fail, each checked against the interpreter's answer:

- a subclass instance, and another class with a class attribute of the same name;
- a deleted attribute (the generic path raises);
- a write through `__dict__`, and a replaced `__dict__`;
- a property added to the class after tier-up, then removed;
- values owned by another thread (the C slow path);
- two writer threads replacing (and freeing) values while two reader threads read through the cache.


## Method calls on ordinary classes: LOAD_ATTR_METHOD_WITH_VALUES

The method cache took only `__slots__` types, where no instance attribute can shadow a method. On an ordinary class
one can, so CPython adds two guards, and so does paal now:

- the instance's inline values are valid (there is no separate dict an attribute could live in);
- the type's shared keys are still at a version taken while the method's name was absent from them.

Inserting a key into shared keys resets their version, so the moment any instance gains an attribute of that name,
the guard fails. `_rt.plan_instance_method` takes that version. The function that assigns versions is static in
dictobject.c; it's an atomic counter on the interpreter state, transcribed for the pinned build.

The cache entry grew to `(type, version, func, keys_version, valid_offset)`, with `keys_version` 0 meaning dict-less.
Tests cover every way to shadow after tier-up: an instance attribute, a `__dict__` write, a replaced `__dict__`, and
reassigning the class method. They also cover a shadow already present at plan time, where the cache is refused.

Because the inliner keys off the method cache, **zero-arg method calls on ordinary classes now inline.** The spliced
body's `self.attr` reads use the same instance-value read, vstack-native, with a miss taking the inline deopt (ceval
re-runs the whole call). A body made only of such reads and specialized arithmetic is pure. The `__slots__` read in
bodies switched to `SrTryNewCompare` as well: load-then-incref raced with a writer on another thread, which could free
the old value in between.


## The in-place operators

`t += x`, `-=` and `*=` (the `NB_INPLACE_*` opargs 13/18/23) now share the int and float fast paths. On guarded
exactly-int or exactly-float operands, in-place is the plain operator, as CPython's specializer also treats it.


## A stack and heap overflow in paal_call (pre-existing)

The new attribute tests install the JIT around pytest's own runner code, so much more code runs compiled. That
crashed with "stack smashing detected" inside `paal_call_kw`, and bisection showed it predates this session.

The cause: `paal_call` and `paal_call_kw` gave `_PyObjectArray_FromStackRefArray` a 5-entry
(`_PY_FASTCALL_SMALL_STACK`) scratch array.

- That function fills up to `MAX_STACKREF_SCRATCH` (10) entries in place, so **any call with 6–10 arguments**
  (counting `self`) overran the C stack.
- Beyond 10 it mallocs and returns the block + 1, which paal then freed as is, so **any call with 11 or more arguments**
  freed an interior pointer.

The helpers now transcribe ceval's `STACKREFS_TO_PYOBJECTS` exactly: an 11-entry scratch passed from its second entry,
and freed from one before. Because the `[-1]` slot is now theirs, they pass `PY_VECTORCALL_ARGUMENTS_OFFSET` as ceval
does, so a bound-method callee prepends `self` in place instead of allocating. `tests/test_call_arity.py` runs calls of
0–15 arguments, positional, keyword and method, natively; it aborts against the old helper.


## Refcount virtualization, continued

A census over the glue suite at the opto tier counts the refcount-touching runtime ops the lowering emits:

| stage                         | removed statically | tag known (no runtime test) |
|-------------------------------|--------------------|-----------------------------|
| doc 38 (tag knowledge only)   | 3 of 139           | 0                           |
| + pinned constants            | 3                  | 0                           |
| + frame-slot forwarding       | 25 of 139          | 12                          |

**Pinned constants** (`FrameFunctionBuilder.sr_pinned`): a code constant (kept alive by the code object every running
frame holds) and a cached method (kept alive by the compiled metadata) are pushed as constant tagged stackrefs. That
means no call and no refcount, and their closes are known no-ops. This is sound for the reason CPython can push
immortal constants tagged: every consumer that keeps a stack value takes its own reference from a tagged one (a heap
store via `MakeHeapSafe`, a return via `AsPyObjectSteal`), and the object outlives the frame. `LOAD_CONST` no longer
calls `paal_frame_const` and then increfs, in either tier.

On its own that changed nothing in the census, because the eager lowering stores every value to its frame slot and the
consumer reloads it, which loses the tag. **`forward_frame_slots`** forwards a stored value to later loads of the same
slot, across extended basic blocks (a block with one predecessor starts from that predecessor's facts). Its
invalidation rules are where the care went:

- **Operand-stack slots and private scratch frames** survive calls: only this function's code writes them.
- **Locals do not.** Python can rebind a caller's local through `frame.f_locals` (PEP 667), from any code a call or a
  close runs.
  - `test_passes.py` checks this with a `__del__` that rebinds the local, a case where no call is handed the frame.
  - Negative control: with the rule removed, the jitted function returns the stale value.
- **A call handed the frame**, localsplus, or a slot address ends every frame fact, because the helper may write the
  window.

What remains (102 of 139) is mostly values reloaded from locals after calls, and values that cross loop headers.
Neither can be resolved without a dataflow analysis that understands loops.

### The limit under free threading

Eliminating an incref/decref *pair* (borrowing instead of owning) is only sound when nothing can free the object
meanwhile. Under free threading, a value read from a shared object (an attribute, a list item) can be replaced and
freed by another thread at any moment. That is exactly why `SrTryNewCompare` exists, and why such pairs must stay.

What can go is what the compiled code itself keeps alive:

- frame-owned values (locals behind `LOAD_FAST_BORROW`);
- pinned constants;
- immortal and deferred objects.

So refcount virtualization here means mostly *knowing* tags and not paying for the runtime tests and no-op closes. It
can't mean the wholesale pair elimination a GIL build allows.


## An open soundness question, recorded

A deferred object's stackref is tagged and holds no reference count. The free-threaded GC keeps such objects alive by
scanning each frame's localsplus up to its stackpointer, which makes on-stack deferred references roots. paal can hold
deferred references outside that window:

- in register-mode temps across a call (the caller's vstack is materialized before safepoints, so this case is
  covered);
- in an inline body's scratch frame (an `alloc8`, not part of any frame). Doc 29 made scratch frames sound by holding
  *owned* references. A tagged one loaded by `SrTryNewCompare` (an attribute holding a class or a function) is not
  owned.

If such an object became unreachable everywhere else during a GC that runs while the body holds it, it could be
collected. That needs a concurrent writer replacing the attribute, plus a GC, plus a deferred value, so it's unlikely.
It is not excluded, though. The fix is one of two:

- make the body strengthen tagged values it holds across a safepoint;
- make scratch frames visible to the GC.


## Next

In rough order of glue-suite payoff:

- **bimorphic call sites:** two-entry feedback and a two-way method cache;
- **inlining calls with arguments** (`v.dot(w)`);
- **direct jitted-to-jitted calls** (call_chain);
- **attribute reads in register mode, so `FOR_ITER` loops can carry:** attr_sum's cached reads still run eager;
- **`FOR_ITER` over lists inline**, and the back-edge periodic check. The check's QSBR report needs a release store,
  which QBE can't express on arm64, so it waits for a judged pyqbe extension or stays a call there.

`make check` clean; full tree (`pytest paal`): 2269 passed, 130 skipped, 8 xfailed.
