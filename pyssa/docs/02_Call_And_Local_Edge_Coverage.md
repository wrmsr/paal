# Call And Local Edge Coverage

## Summary

This slice tightens the first implementation around two important CPython 3.14
areas:

- the modern call stack protocol;
- packed local superinstructions and maybe-unbound locals.

No broad new architecture was added. The goal was to make the existing pipeline
less fragile against real bytecode emitted by CPython 3.14.5 and to add tests
that pin the behavior.

Validation commands run for this slice:

```text
make check
make test
```

Both pass at the time this document was written.

## Call Forms

The first slice represented plain `CALL`, but testing additional call shapes
found an important 3.14.5 detail: `CALL_FUNCTION_EX` has a raw flag byte in the
code stream, but `dis` reports it as having no formal argument. The lowering now
uses the raw byte for the HIR `flags` attribute instead of forcing the opcode
through the normal `arg` path.

The tests now cover:

```python
def _call_len(x):
    return len(x)


def _call_kw(f, a):
    return f(x=a)


def _call_ex(f, args):
    return f(*args)
```

These call forms are represented in HIR as:

```text
py_load_global
py_call
py_call_kw
py_call_function_ex
```

They remain rejected by QBE projection. That is deliberate. The HIR can now
preserve their stack and effect shape, but QBE lowering should not invent
runtime semantics for globals, kwargs, vectorcall, or `*args` until the helper
ABI is designed.

## Null Marker Handling

CPython 3.14 call bytecode can place the `NULL` marker either through
`LOAD_GLOBAL` with the low-bit flag or through a separate `PUSH_NULL`. The
lowerer now pops both the callable side and the marker side for `CALL` and
`CALL_KW`, leaving only the call result on the simulated stack.

The HIR call op records the callable, user arguments, keyword-name tuple when
present, and marker value. This is intentionally more explicit than a simple
`callee + args` model because later lowering will need to distinguish normal
function calls, method calls, and other CPython call protocol variants.

## Packed Local Superinstructions

Tests now cover real bytecode using:

- `LOAD_FAST_LOAD_FAST`;
- `STORE_FAST_STORE_FAST`;
- branch-local loads after the packed stores.

Packed local operands are decoded as high-nibble/low-nibble local indexes. For
`STORE_FAST_STORE_FAST`, the high-nibble local receives the top-of-stack value
first, matching CPython's assignment behavior for tuple-like unpacking patterns.

This keeps the v1 lowering honest around a common 3.14 optimization without
requiring us to despecialize bytecode back into fake primitive opcodes.

## Maybe-Unbound Locals

The test suite now includes a function where a local is conditionally assigned
and then loaded:

```python
def _maybe_unbound(x):
    if x:
        y = 1
    return y
```

The abstract-state pass merges `BOUND` and `UNBOUND` into `MAYBE`, and HIR
lowering creates an explicit `const_unbound` edge argument plus a
`check_local_bound` operation at the `LOAD_FAST_CHECK` site.

QBE projection rejects this HIR. That is the intended fail-closed behavior for
now: QBE cannot receive a maybe-unbound local sentinel until we have a concrete
runtime representation and deopt/exception behavior for the unbound-local path.

## Result

The compiler frontend now handles more of the bytecode CPython emits for normal
application code while keeping a strict boundary between:

- bytecode/HIR representation, where Python semantics are explicit; and
- QBE projection, where only the currently designed low-level subset is allowed.

The most important remaining gap in this area is designing the helper ABI for
globals, attributes, and calls. Until then, those operations should continue to
be represented in HIR but rejected by QBE.
