# Arm64 ABI Notes

Status: early policy notes for Linux arm64 and macOS arm64.

## Scope

The project currently targets Linux arm64 and macOS arm64. The assembler emits generic AArch64 instructions, but ABI
policy belongs in the runtime/lowering layer, not in raw instruction encodings.

For the subset used so far, both platforms are compatible:

- integer/pointer arguments in `x0` through `x7`
- integer/pointer return value in `x0`
- link register in `x30`
- stack pointer kept 16-byte aligned at public call boundaries
- C calls via `blr` to a function pointer

This is why the current `call_u64_func(addr)` smoke test is useful: it validates that a generated no-argument function
can be called from C and return a `uint64_t` through the platform C ABI.

## Shared Policy

Generated code should follow these rules on both Linux arm64 and macOS arm64:

- Do not use `x18`.
- Treat `x0`-`x7` as argument/result registers.
- Treat `x9`-`x15` as caller-saved scratch.
- Use `x16`/`x17` for indirect call targets and call veneers.
- Preserve callee-saved registers before clobbering them: `x19`-`x28`, plus `x29`/`x30` when making nested calls.
- Keep `sp` 16-byte aligned before every C helper call.
- Do not rely on any red-zone behavior.
- Do not emit varargs calls for initial helpers.
- Do not pass arguments on the stack in initial helpers.
- Keep helper signatures pointer/integer-only at first.

## Known Darwin Concerns

macOS arm64 follows the same broad AArch64 shape for normal integer/pointer C calls, but has platform-specific rules
that are easy to trip over later:

- `x18` is reserved by the platform. Portable generated code must never use it.
- Darwin may have stack/red-zone behavior that Linux does not. Portable generated code should not depend on it.
- arm64e pointer authentication may matter eventually for some environments. Initial code should keep indirect calls
boring and avoid inventing platform-specific call machinery until needed.
- Variadic calls and some aggregate argument/return cases are ABI-sensitive. Initial runtime helpers should avoid them.

## Known Linux Concerns

Linux arm64 follows the standard AAPCS64 shape closely, but portable generated code should still avoid relying on Linux
allowances that Darwin does not share:

- Do not treat `x18` as available scratch even if it appears unused.
- Do not rely on a red zone.
- Do not assume stack arguments or aggregate passing rules until deliberately implemented and tested.

## Current Smoke-Test Coverage

`paal._rt.call_u64_func(addr)` checks this path:

```text
C test trampoline
  -> generated AArch64 function pointer
  -> generated code returns uint64_t in x0
  -> C trampoline returns Python int
```

It does not by itself prove that generated code can safely call arbitrary C helpers. For helper-call smoke tests, the
generated function must preserve its own return address before `blr`, because `blr` overwrites `x30`.

Minimal nested-call shape:

```asm
stp x29, x30, [sp, #-16]!
mov x16, helper_address
blr x16
ldp x29, x30, [sp], #16
ret
```

This shape keeps `sp` aligned, preserves the generated function's original return address, and works for a helper that
takes no arguments and returns an integer/pointer in `x0`.

## Near-Term Plan

Before generated Python-frame code is attached through PEP 523:

1. Keep helper signatures simple: pointer/integer arguments only, no varargs, no structs.
2. Centralize register roles in the arm64 lowering layer.
3. Add tests for generated-code-to-helper calls on both Linux arm64 and macOS arm64.
4. Add explicit prologue/epilogue emission helpers that save all callee-saved registers they use.
