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

Checkpoint: the first attach-code path is working on Linux arm64.

- Runtime code state now has a `READY` status, an entry pointer, a strong `CodeMemory` reference, optional metadata, and
  a `native_calls` counter for early diagnostics.
- `paal._rt.attach_code(code, mem, entry_offset, metadata=None)` attaches already-executable memory to a code object.
  Replacement is intentionally refused for now so executable memory is not swapped out while another thread might be
  entering it.
- The eval-frame hook now detects `READY` code and calls a generated entry with the intended three-register shape:
  `PyThreadState*`, `_PyInterpreterFrame*`, and a placeholder third pointer. The third pointer is currently `NULL`
  because the simple code-state array can move on growth; a stable per-code allocation or handle will be needed before
  generated code can safely dereference JIT metadata.
- Added `load_const_newref` to the helper table and proved a normal Python function can be replaced while the hook is
  installed: a function whose interpreter result is `13` returns its docstring constant through generated native code,
  then returns to normal behavior after `paal.shutdown()`.

Next target: make the per-code runtime record stable enough to pass into generated code, then compile a constant-return
function through the JIT thread instead of manually attaching native bytes in a test.

Checkpoint: per-code runtime records are now pointer-stable.

- The code table now stores pointers to individually allocated `PaalCodeState` records instead of storing records
  inline in a growable array. The array can still grow, but the per-code record address handed to native code remains
  stable.
- The eval-frame hook now passes the stable `PaalCodeState*` as the third generated-entry argument instead of `NULL`.
- Added a diagnostic helper, `code_state_matches_frame`, that returns a new Python `bool` indicating whether the entry's
  third argument matches the current frame's code object. The attached-code test proves generated code can pass
  `x0`/`x1`/`x2` through to a helper and return the helper's `PyObject*` result.

Next target: move constant-return compilation out of the manual test path and into the Python JIT thread, using
`CodeInfo` and the existing helper table to emit and attach native code for a tightly matched constant-return function.
