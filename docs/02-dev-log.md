# Development Log

## 2026-05-29

- Milestone 0 is the first implemented target: build and import `paal._rt`, with `get_build_info()` exposed through the
  public internal runtime package.
- The active local interpreter is CPython 3.14.5 free-threading on Linux arm64. `Py_GIL_DISABLED` is enabled.
- Packaging is intentionally plain setuptools plus `setup.py`; install/build does not use CMake.
- On macOS, the extension link needs `-bundle -undefined dynamic_lookup` so Python symbols resolve from the embedding
  interpreter at import time. This is wired into both `setup.py` and the CLion-only CMake target.
- `CMakeLists.txt` exists only for CLion project support. It should not become the packaging source of truth.
- CMake is configured around `PAAL_PYTHON_EXECUTABLE`. If unset, it defaults to `.venv/bin/python` when present, then
  falls back to searching for `python3.14t`, `python3.14`, and `python3`. The selected interpreter reports its own
  `sysconfig` include paths and extension suffix, avoiding assumptions about the system `python3`.

Checkpoint: milestones 0 and 1 are working on Linux arm64.

- `paal._rt` is a C11, PEP-489 extension. Its native source files live under `paal/_rt/`, but that directory is not a
  Python package.
- `paal.install()`, `paal.uninstall()`, and `paal.is_installed()` are exposed through the public `paal` package.
- The installed PEP 523 hook delegates directly to `_PyEval_EvalFrameDefault`; it does not compile, count, allocate, or
  call back into Python yet.
- Installation refuses to replace any non-default eval-frame hook. This keeps hook composition out of the first phase.
- Verified through both setuptools editable install and the CLion-only CMake target.

Next target: milestone 2, a C-side code-object table with per-code call counters while still delegating every frame to
CPython's default evaluator.

Checkpoint: milestone 2 is working on Linux arm64.

- The eval-frame hook now obtains the current `PyCodeObject*` through CPython 3.14 internals and updates runtime state
  before delegating to `_PyEval_EvalFrameDefault`.
- Runtime code state is currently a simple per-module C array keyed by strong-referenced code objects. It is protected
  by a CPython thread lock and intentionally favors clarity over lookup speed.
- Public APIs added: `paal.get_code_state(obj)` and `paal.disable_code(obj)`. Both accept code objects or function-like
  objects with `__code__`.
- Disabled code continues to run in CPython but no longer increments its paal counter.
- Pulling in `pycore_interpframe.h` requires building as a CPython core module for header access. CPython's internal
  inline headers currently require `-Wno-unused-parameter` alongside the existing `-Werror` policy.

Next target: milestone 3, compile-request queue plumbing and a single Python JIT thread that receives hot code objects
but marks them unsupported instead of compiling.

Checkpoint: milestone 3 is working on Linux arm64.

- Runtime code states now include `COUNTING`, `QUEUED`, `DISABLED`, and `FAILED`.
- `paal.install(threshold=N)` starts a daemon Python JIT thread after installing the eval-frame hook. The hook increments
  counters and queues code objects once their counter crosses the threshold.
- The C runtime exposes `enqueue_compile_request()`, `take_compile_request()`, `mark_failed()`, and a per-thread
  `set_thread_disabled()` flag. The JIT thread disables paal handling for itself before draining the queue.
- The Python JIT thread intentionally does not compile yet. It takes queued code objects and marks them `FAILED` with
  reason `unsupported`, proving the C-to-Python queue plumbing without adding compiler behavior.
- `paal.shutdown()` stops the JIT thread and uninstalls the eval-frame hook. Uninstall clears pending compile requests
  and resets still-queued code back to `COUNTING`, avoiding stale work across install cycles.

Next target: milestone 4, `CodeInfo` snapshots. The C runtime should expose stable code-object metadata to Python so the
future compiler can decide what it supports without hard-coding raw CPython struct offsets in Python.

Checkpoint: native runtime switched from C11 to C++20.

- The extension source is now `paal/_rt/_rt.cc`.
- The build remains intentionally C-style. No STL, no RAII, and CPython interactions still use plain C API patterns.
- `setup.py` and the CLion-only CMake project both compile the native runtime as C++20.
- This was done before milestone 4 so future CPython-runtime work starts from the intended native language target.

Checkpoint: milestone 4 is working on Linux arm64.

- The runtime exposes `paal._rt.get_code_info(code)`, returning a stable dictionary snapshot of CPython code-object
  metadata needed by the future Python compiler.
- Public `paal.get_code_info(func_or_code)` wraps that dict in a frozen `paal.CodeInfo` dataclass.
- Snapshot fields currently include the code object, argument counts, locals counts, stack size, flags, bytecode, consts,
  names, varnames, cell/free vars, filename, qualname, first line, and exception table.
- C uses CPython code-object fields for 3.14-private integer metadata and CPython getter functions for derived bytecode
  and locals/cell/free variable tuples where available.

Next target: milestone 5, executable code memory on arm64. Linux arm64 is the current active platform, but the runtime
should keep the platform split clear so macOS arm64 support remains straightforward.

Checkpoint: milestone 5 is working on Linux arm64.

- `paal._rt.CodeMemory(size)` allocates page-backed writable memory with `mmap`, supports bounded writes, transitions to
  read/execute with `mprotect`, and flushes the instruction cache with `__builtin___clear_cache`.
- `paal._rt.call_u64_func(addr)` is a testing trampoline for no-argument native functions returning `uint64_t`.
- The smoke test emits AArch64 bytes for `mov x0, #42; ret`, makes the page executable, and calls it successfully.
- The implementation intentionally keeps platform-specific code minimal. Linux and Darwin both use the same POSIX
  `mmap`/`mprotect` shape for now; Darwin may need `MAP_JIT` or hardened-runtime handling later, but that is isolated to
  the code-memory allocation/protection path.

Next target: milestone 6, a minimal Python arm64 assembler so native bytes stop being handwritten in tests.

Checkpoint: milestone 6 has started and the first assembler slice is working.

- Added `paal.arch.arm64` for register constants and `paal.arch.arm64asm.Arm64Assembler` for byte emission.
- The assembler currently supports enough to replace handwritten return-42 bytes: `movz`, a narrow `mov_imm`,
  `mov_reg`, `ret`, and raw 32-bit word emission.
- Tests include golden instruction encodings and execute assembler-generated `mov x0, #42; ret` through `CodeMemory`.

Next target: extend the assembler toward helper-call smoke tests: load/call support such as `blr`, literal or immediate
address materialization, and basic branch/null-check instructions.
