# 20 — the method-call inline cache

Numeric fast paths (docs 18–19) specialize *values*; this specializes *dispatch*. Under `install(specialize=True)`, a
monomorphic `LOAD_ATTR` method-form site tiers up to a guarded inline cache that skips both the attribute lookup and the
bound-method allocation on the hot path — the piece the baseline leaves entirely unoptimized (it does a full
`PyObject_GetAttr`, materializing a bound method, on every call).


## The correctness crux, and how the first cut sidesteps it

A method inline cache is where a bug is *silent*: call the class method when an instance attribute shadows it, and the
program is quietly wrong. CPython's `LOAD_ATTR_METHOD_WITH_VALUES` needs three guards — receiver type identity, the
type's `tp_version_tag` (catches a reassigned method / MRO change), **and** that the object's instance dict/values don't
shadow the name. That third guard, over free-threaded managed-dict internals, is the subtle part.

This first cut takes the subset where the third guard is **unnecessary and provably so**: **dict-less receiver types** —
no managed dict (`Py_TPFLAGS_MANAGED_DICT` unset) and `tp_dictoffset == 0`, i.e. `__slots__` classes and dict-less
built-ins. Such instances *have no instance dict*, so nothing can shadow a class method, and a type-identity +
`tp_version_tag` guard is complete. Managed-dict classes are deliberately left generic (verified by a test) — they are
the documented follow-up, needing the instance-shadow guard.


## The pieces

**Resolution (compile time, Python — `codegen._resolve_method`).** Given the recorded monomorphic receiver type `T` and
the attribute name (`co_names[oparg >> 1]`), it accepts the site only if: `T` is dict-less, nothing in `T`'s MRO
overrides `__getattribute__` (so lookup is generic), the name resolves via the MRO to a **plain function** (a
bound-method call is `func(self, ...)`, so the LOAD_METHOD `(func, self)` shape is equivalent), and `T.tp_version_tag`
(read via `ctypes` at the offset from the new `_rt.get_type_layout()`) is nonzero. It returns `(type_addr, version,
func_addr)`. All of this is pure Python over introspection — no new C beyond the one layout accessor.

**Keep-alive.** The type and function addresses are baked into the machine code, so the `type` and `function` objects
are pinned in the compiled metadata (which `co_extra` holds for the code's lifetime) — the baked addresses, and the
version guard's target `T`, can't dangle.

**The fast path (`lowering._lower_method_cache`).** For a method-form `LOAD_ATTR` (`owner -- attr, self_or_null`):

```
owner_o = borrow(owner)
if Py_TYPE(owner_o) == cached_type:                 # receiver identity
    if *(cached_type + version_offset) == cached_version:   # tp_version_tag unchanged
        push (new-ref cached_func, owner-as-self)   # the LOAD_METHOD shape; owner MOVES to the self slot
        # a following CALL consumes (func, owner, args) as func(owner, args) - no bound method allocated
    else: deopt
else: deopt
deopt: generic LOAD_ATTR   # full getattr -> bound method + NULL self
```

`owner` is *moved* to the `self_or_null` slot (not closed), and `func` gets a fresh reference — so on both the fast and
generic paths a following `CALL` closes exactly the live refs, and refcounts balance. Nothing here allocates or runs
Python (a borrowed type read + an incref of the pinned function), so the fast path has **no safepoint and no error
edge**; a guard miss is the usual inline deopt to the generic lowering.


## Proven (`paal/tests/test_method_cache.py`)

- A `__slots__` method call is inline-cached and correct across many receivers.
- Chained calls (`v.scaled(k).norm2()`) cache both sites.
- **Version invalidation**: reassigning `Box.get` bumps `tp_version_tag`, the guard fails, and the generic path returns
  the *new* method's result — the key correctness test.
- **Safety boundary**: a regular (managed-dict) class method is *not* cached, and instance shadowing (`obj.m = ...`) is
  respected via the generic path.


## Receiver-type feedback

To profile receiver types, `LOAD_ATTR` was added to `INSTRUMENTED_OPS`; its one operand (the receiver) is recorded like
any other, so `get_type_feedback` shows the receiver type per site. This is what the resolver consumes.


## What's next

- **Managed-dict types** — the common `self.method()` case in ordinary classes. Add the instance-shadow guard (the
  inline-values / keys-version check) to extend the cache beyond dict-less types. This is the bigger, subtler half.
- **Cache the bound C-method / builtin** case (`str.upper`, `list.append`) — the resolved member is a method descriptor,
  not a plain function; a different push shape.
- Fold into the emerging typed IR (#3): a cached call site *knows the callee*, which the trace analysis can use to
  propagate the return type and specialize the following ops.
