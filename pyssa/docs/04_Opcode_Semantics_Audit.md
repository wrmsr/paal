# Opcode Semantics Audit

## Summary

This slice was a final audit pass over the initially supported opcode families.
It found and fixed one important HIR type issue:

```text
IS_OP returns a Python bool object when used as an expression.
It should not be modeled as an internal branch-only boolean value.
```

Validation commands run for this slice:

```text
make check
make test
```

Both pass at the time this document was written.

## IS_OP Result Type

The first lowering treated `IS_OP` as producing the internal HIR `bool` type.
That is only appropriate for values already normalized for control flow. In
Python expression position:

```python
def f(a, b):
    return a is b
```

the result is a Python object, specifically one of the bool singletons.

HIR now lowers `IS_OP` to:

```text
py_is_op(...) -> pyobject
```

If that result is later consumed by a branch, branch lowering can explicitly
insert or use truthiness conversion. This keeps expression semantics and control
flow semantics separate.

The QBE projection follows the HIR type:

```text
py_is_op returning pyobject -> QBE l
```

## Added Coverage

The test suite now pins:

- `IS_OP` expression lowering returns a `pyobject`;
- QBE projection includes a `pyssa_is_op` helper call;
- unary negative still lowers as a Python object operation;
- the existing QBE loop smoke and fail-closed tests still pass.

This complements earlier coverage for:

- inline caches;
- exception table parsing;
- CFG branch and loop construction;
- local superinstructions;
- maybe-unbound locals;
- normal, keyword, and `*args` call representation;
- unsupported opcode rejection.

## Resulting V1 Boundary

The v1 frontend now covers the intended first useful subset:

- exact CPython 3.14.5 bytecode decoding;
- cache-aware offsets;
- zero-cost exception table parsing;
- normal CFG construction with visible exception successors;
- stack/local abstract-state analysis;
- block-argument HIR;
- common local, branch, loop, operation, and call-shape representation;
- QBE projection for a deliberately restricted non-call/non-exception subset;
- direct QBE acceptance smoke when `qbe/qbe` is built.

The remaining unsupported areas are explicit and tested as rejected where they
touch the current surface.
