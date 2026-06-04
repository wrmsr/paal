# QBE And Exception Hardening

## Summary

This slice adds two pieces of hardening around the v1 pipeline:

- a QBE acceptance smoke test for generated IL;
- an explicit fail-closed boundary for exceptional CFG lowering.

Validation commands run for this slice:

```text
make check
make test
```

Both pass at the time this document was written. The local `qbe/qbe` binary was
built manually with:

```text
make -C qbe
```

The generated build artifacts are covered by `qbe/.gitignore`.

## QBE Acceptance Smoke

The QBE renderer previously produced plausible IL for the supported subset, but
plausible is not enough. This slice adds an optional pytest that runs the
generated QBE for the `sum_to` loop fixture through the local `qbe/qbe` binary
when that binary is present.

The test is intentionally optional:

```text
if qbe/qbe exists:
    render supported HIR to QBE IL
    feed it to qbe
    assert qbe exits successfully and emits assembly
else:
    skip
```

This keeps a fresh checkout usable before QBE is built, while giving local
development a direct parser/backend check.

The smoke test exercises:

- function parameter rendering;
- block labels;
- QBE phis from HIR block params;
- helper calls;
- `w` boolean values;
- `jnz` branches;
- loop backedges;
- `ret l`.

QBE accepted the generated IL and emitted amd64 assembly in the current
workspace.

## Exceptional CFG Boundary

Before this slice, trying to lower a function with a `try`/`except` block failed
later as an unreachable-block error. That was technically fail-closed, but the
diagnostic was misleading: the actual unsupported feature is exceptional CFG
lowering, not arbitrary dead code.

The HIR entry point now checks for bytecode blocks with exceptional successors
and raises:

```text
exceptional CFG lowering is not implemented for blocks [...]
```

The CFG still represents exception edges. The new test validates both sides:

- `build_cfg()` exposes exceptional successors for a `try`/`except` fixture;
- `compile_code()` raises a clear `LoweringError` before HIR construction.

This keeps the boundary honest:

```text
Exception table parsing: implemented.
Exception CFG construction: implemented.
Exception HIR lowering: deliberately rejected.
QBE lowering of exceptions: deliberately rejected.
```

## Why This Matters

The frontend must never accidentally treat Python exception handling as ordinary
fallthrough control flow. CPython 3.14 uses zero-cost exception tables, so handler
edges are invisible if the compiler only looks at visible jump opcodes.

By parsing tables and attaching exceptional successors now, later exception HIR
work can build on the correct CFG. By rejecting HIR lowering explicitly now, v1
cannot silently miscompile protected bytecode.

The QBE smoke test serves a similar purpose on the backend side. It verifies
that the rendered subset is not only internally consistent but also acceptable
to the actual inherited backend.

## Current Boundary

The supported end-to-end QBE subset is still intentionally small:

- simple function parameters;
- constants through helper calls;
- generic binary operations through helper calls;
- boolean comparisons through helper calls;
- normal branches and loops;
- QBE phis for block params;
- object returns.

The unsupported areas remain:

- exception handlers;
- globals;
- attributes;
- calls;
- maybe-unbound local checks;
- refcount ownership;
- deopt snapshots;
- direct QBE in-memory construction.

These boundaries are now tested more directly.
