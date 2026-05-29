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
