# Development Log

## 2026-05-29

Checkpoint: the milestone 6 helper-call slice is working again on Linux arm64.

- The Python arm64 assembler now supports `movk`, full 64-bit immediate materialization through `movz`/`movk`,
  `stp` pre-index, `ldp` post-index, and `blr`.
- Stack-pointer register 31 is accepted only where needed for base-register encodings, while ordinary register operands
  still use the existing `x0` through `x30` validation.
- The runtime exposes `paal._rt.get_helper_addrs()` with an initial `return_42` helper. This is deliberately tiny, but
  establishes the runtime-owned helper-address API that generated code should use instead of `ctypes`.
- The helper-call smoke test emits generated code that saves `x29/x30`, loads the helper address into `x16`, calls it
  with `blr`, restores `x29/x30`, and returns through the existing `call_u64_func` trampoline.

Next target: milestone 7, expand the helper table from smoke-test helpers toward the real generated-code ABI helpers:
`load_fast_newref`, `binary_add`, `decref`, and the metadata/offset shape needed by the first attached native entries.

Checkpoint: milestone 7 has started with the first real helper table entries and branch assembler support.

- `paal._rt.get_helper_addrs()` now exposes `incref`, `decref`, `binary_add`, and `load_fast_newref` alongside the
  existing smoke-test `return_42` helper.
- `load_fast_newref` reads CPython 3.14 `_PyInterpreterFrame` locals through the runtime layer and returns a new
  reference, keeping Python-side codegen away from raw frame layout details.
- The arm64 assembler now supports symbolic labels plus unconditional `b` and 64-bit `cbz` patching. Tests cover golden
  branch encodings and an executable `cbz` smoke path through `CodeMemory`.

Next target: add the generated-entry attachment path so the eval-frame hook can call native code for a selected code
object. A constant-return function is still the smallest useful target before compiling `def f(a, b): return a + b`.
