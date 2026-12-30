# `x.llpy2` — Next Directions & Roadmap (Near / Mid / Long Term)

> **Context:** Snapshot of where `x/llpy2` stands after initial ground-breaking (`db4d621`, `2c219f4`), and concrete
> engineering directions to pick up when we return to it. See [DESIGN.md](./DESIGN.md) for the core architecture and
> round-2 benchmark/experimental notes.

## Current Baseline (Already Working & Tested)

- **Strictly layered architecture:** Core `x/llpy2` (`types`, `decls`, `cimport`, `lowering`, `mir_backend`,
  `mir_fast`, `sim`, `driver`) is 100% CPython-agnostic; `x/llpy2/cpy` (`PyObj`, `PyRef`, `@pyfunc`, `@pyclass`,
  `@pymethod`, `@pyprop`, `PyExtensionGlueBuilder`, `PyExtensionCompiler`) sits cleanly on top.
- **Four working execution / compilation paths from the exact same typed Python AST:**
  1. **AOT Native ELF64 / Mach-O** (`Llpy2Lowerer` -> `paal.tools.c.ir` -> `QbeCodeGenerator` -> `ElfLinker` / `MachoLinker`).
  2. **Shared IR -> `paal.mir`** (`IrToMirEmitter`, standalone `CodeMemory` stub and `emit_inline`).
  3. **Direct AST -> `paal.mir` fast-path** (`Llpy2MirFastLowerer`: ~303 us/fn vs ~1095 us/fn via `paal.tools.c.ir`, ~3.6x
     faster, with AST caching and `likely()`/`unlikely()` -> `cold=True` block placement).
  4. **Pure-Python ABI Simulator / Mini-Miri** (`Llpy2Simulator`: `bytearray` + `LayoutCalculator` bit-exact C ABI,
     NULL/OOB/use-after-scope traps, thread-safe atomics & TLS, pluggable `externs={...}`).
- **Live + build-time `cimport`:** Parses real C headers (including free-threaded CPython 3.15.3t `<Python.h>`), emits
  mypy-clean `.pyi` stubs, and serializes/reloads compact pruned JSON ABI snapshots (~42.6 KB, ~2.9 ms reload vs
  ~2535 ms live parse — ~862x faster).
- **Initial `_rt` port proven live:** `RawWords` (`@cpy.pyclass`), `atomic_read_u64`/`atomic_write_u64`,
  `MiniThreadCodeState` + `MiniActiveCodeGuard` (`with` RAII), and owned `PyRef` RAII compiled with zero C codegen into
  a live free-threaded CPython 3.15.3t `.so` (4-thread concurrent stress passing, GIL remains disabled).

---

## Near-Term Directions (Concrete Next Milestones)

### 1. Full `paal/llpy` Parity & Drop-In Replacement (`mir_fast.py` + `x/llpy2/cpy/`)
Goal: Make `x.llpy2` capable of superseding `paal/llpy` cleanly with zero startup-time regression.
- **Pluggable MIR intrinsic hooks (preserving strict layering):** Add an intrinsic-hook registry on
  `Llpy2MirFastLowerer` so `x/llpy2/cpy/mir_intrinsics.py` can register CPython MIR macros (`paal.cpy.ops`: `Incref`,
  `Decref`, `SrNew`, `SrClose`, `SrBorrow`, `SrDup`, `SrTryNewCompare`, `ColdCall`/`ColdExit`) without core `x/llpy2`
  importing `paal.cpy`.
- **`exact=` type-address specialization & Vault relocations:** Carry `exact: Mapping[Value, int]` provenance through
  casts/params (matching `paal/llpy/lowering.py`), distinguish `ScalarConst` vs relocatable `Const` / symbol-backed
  Vault operands, and support `paal/llpy/preserve.py`-style preserve-CC native stubs.
- **Side-by-side port & benchmark:** Port 2–3 hot `paal/llpy` helpers (e.g., `PyList` fast path, `PyDict` lookup,
  comparison helpers) to `x.llpy2` and diff the emitted QBE/machine code + JIT compile latency against `paal/llpy`.

### 2. Shared-Library TLS for `dlopen()`-ed `.so` / `.dylib` Extensions (`paal/tools/c` + `paal.qbe`)
Goal: Fix the real TLS gap uncovered when porting `reclaim.hh`'s `thread_local ThreadCodeState *tls_tcs` into a `.so`.
- Today `paal/tools/c` emits ELF Local-Exec TLS (`%fs:tpoff`), which works in main executables and `Llpy2Simulator`, but
  multi-threaded `dlopen()`-ed `.so` shared libraries collide with pthread TCBs.
- Implement **Initial-Exec TLS** (matching `_rt`'s `RT_TLS_FAST` / `tls_model("initial-exec")`):
  - `amd64-linux`: `R_X86_64_GOTTPOFF` GOT entry + `PT_TLS` + `DT_FLAGS = DF_STATIC_TLS` + `R_X86_64_TPOFF64`.
  - `arm64-linux`: `R_AARCH64_TLSIE_ADR_GOTTPREL_PAGE21` / `LD64_GOTTPREL_LO12_NC` + `R_AARCH64_TLS_TPREL64`.
- Implement **General-Dynamic TLS** (`R_X86_64_TLSGD` + `__tls_get_addr` / `R_AARCH64_TLSDESC_*`) for general `.so`
  libraries that don't want `DF_STATIC_TLS`, plus Mach-O TLV (`__DATA,__thread_vars` / `tlv_bootstrap`) in
  `MachoLinker(SHARED_LIB)`.

### 3. Compile-Time Generics & Monomorphization (`Vec[T]`, `HashMap[K, V]`, `Slice[T]`)
Goal: Eliminate `_rt`'s C++ STL usage (`std::vector`, `std::unordered_map`, `std::string`) with zero exceptions, zero
RTTI, and zero `libstdc++`/`libc++` dependency.
- Support `ta.Generic[T]` on `@ll.struct` and `@ll.fn` with compile-time monomorphization (`Vec[u64]` -> `Vec__u64`,
  `HashMap[u64, Ptr[CodeEntry]]` -> `HashMap__u64__Ptr_CodeEntry`) across all three engines (`Llpy2Lowerer`,
  `Llpy2MirFastLowerer`, `Llpy2Simulator`).
- Build a tiny zero-dependency `x/llpy2/std/` library: `Vec[T]`, `Slice[T]` (`{ptr, len}` fat pointer), `HashMap[K, V]`
  (open-addressed Robin Hood / Swiss-style table), `Arena`, and `LockGuard` (`PyMutex` / futex / spinlock).

### 4. Build-Time ABI Snapshot CLI & `lite` Startup Integration
Goal: Make `<Python.h>` + `<internal/pycore_*.h>` introspection completely invisible to user-process startup.
- Add a clean CLI (`python -m x.llpy2.cimport`) that takes a `PlatformBundle` (host or cross-target) and a header
  manifest and emits BOTH:
  - A compact `.abi.json` snapshot (reloads in a few ms with zero C preprocessing / `paal.tools.c.parsing` imports — safe for
    `lite` user-process mode).
  - A matching `.pyi` stub module checked into or generated for mypy/PyCharm autocomplete on `PyObject`,
    `_PyThreadStateImpl`, `PyDictKeysObject`, `_qsbr_thread_state`, etc.
- Stamp snapshots with an ABI fingerprint (`sys.version_info`, `Py_GIL_DISABLED`, `sizeof(PyObject)`, target triple) so
  mismatched snapshots fail loudly or trigger an automatic rebuild.

### 5. Richer `x/llpy2/cpy` CPython Interop Layer (Still Strictly Layered!)
Goal: Cover the remaining C-API surface used across `paal/_rt/*.cc`.
- **Argument handling:** Default values & keyword arguments (`METH_FASTCALL | METH_KEYWORDS`), `PyObject *` optional
  nullable args, `bytes`/`str`/`Py_buffer` (`PyObject_GetBuffer` + RAII `PyBufferGuard` auto-calling
  `PyBuffer_Release`!), and `PyTuple`/`PyDict` helpers.
- **Richer `@cpy.pyclass`:** Writable properties (`@prop.setter` -> `PyGetSetDef.set`), sequence/mapping/call/repr/iter
  slots (`Py_sq_length`, `Py_mp_subscript`, `Py_mp_ass_subscript`, `Py_tp_call`, `Py_tp_repr`), buffer protocol
  (`Py_bf_getbuffer`), optional GC support (`Py_tp_traverse`/`Py_tp_clear`), and per-module state (`m_size > 0` +
  `PyModule_GetState` for subinterpreter isolation).
- **Error-propagation ergonomics:** Clean `check_py(...)` / `PyErr` propagation helpers paired with `PyRef` RAII so
  early error returns can never leak refcounts.

---

## Mid-Term Directions

### 6. Incremental Hybrid Port of `paal/_rt` (Module-by-Module Replacement)
Because `x/llpy2` emits standard C-ABI ELF64 / Mach-O `.o` objects, `_rt` does NOT need a big-bang rewrite — individual
translation units can be ported one by one and linked alongside remaining `.o` files (and eventually linked entirely
with `ElfLinker`/`MachoLinker` + zero host C++ compiler!):
- **Wave 1 (lowest friction, highest boilerplate elimination):**
  - `layout.cc` (~800 LOC): 100% replaced by `cimport` ABI snapshots!
  - `words.cc` (`RawWords` + atomic memory helpers), `codememory.cc` (`mmap`/`mprotect` arena), `virtpool.cc`.
- **Wave 2 (RAII + atomics + intrusive registries):**
  - `reclaim.cc` (`ThreadCodeState`, `ActiveCodeGuard`, `FramelessGuard`, QSBR sweep — once Initial-Exec TLS lands),
    `helpers.cc`, `structs.cc`, `noted_types.cc`, `watches.cc`.
  - Replace C++ `RT_METHOD` / `RT_HELPER` static constructors with compile-time flat `.rodata` tables (zero startup init
    cost!).
- **Wave 3 (core runtime):**
  - `codestate.cc`, `plans.cc`, `calls.cc`, `hir_frames.cc`, `eval.cc`, `deopt_vm.cc`, `rt.cc`.

### 7. Shared IR Promotion & Optimization Passes (`paal/tools/c/ir` -> Shared IR)
- Once both `paal/tools/c` and `x/llpy2` stabilize, consider lifting `paal.tools.c.types` + `paal.tools.c.ir` into a shared package (`x/ir` or
  `paal/cir`) while preserving strict `paal/{qbe,asm}/lite` separation.
- **High-leverage IR passes for `llpy2`:**
  - **`mem2reg` (SSA promotion):** Promote non-address-taken stack `Alloca`s to SSA `Phi`s before QBE — improves both
    generated code quality and QBE compile speed (especially for `llpy2`, which alloca-lowers mutable Python locals).
  - **`IrBlock.cold` + `IntConst.is_addr`:** First-class hot/cold layout and Vault-relocation metadata directly in the
    shared IR.
  - **Alias/const metadata & tail-call optimization:** `noalias` hints for `Ref[T]` parameters, GVN/LICM, and sibling
    tail-call lowering for interpreter/deopt dispatch loops (`deopt_vm.cc`).

### 8. Debugging & Verification Tooling (DWARF + Simulator Power-Ups)
- **Source-level DWARF for `.py` files:** Thread Python AST `(filename, lineno, col_offset)` into `paal.tools.c.ir.DbgLoc` ->
  `paal.qbe` -> `paal.asm` DWARF line tables so `gdb`, `lldb`, and `perf` resolve stack frames directly to `llpy2` `.py`
  lines!
- **Pure-Python Miri power-ups in [sim.py](file:///work/git/x/llpy2/sim.py):**
  - **Uninitialized-memory detection:** Per-byte initialized bitmask on `_SimRegion` catching reads of uninitialized
    stack/padding bytes.
  - **Trace & watchpoint hooks:** `on_stmt(node, frame)` and memory-write watchpoints for interactive `pdb` / PyCharm
    debugging of low-level code.
  - **Deterministic concurrency fuzzer (mini-Loom):** Yield points around every `atomic_*` op in `Llpy2Simulator` to
    systematically explore interleavings in lock-free algorithms (like `reclaim.cc` QSBR and `codestate.cc` queues!).
  - **`ctypes` auto-bridge:** Optional automatic `extern_fn` bridge to `libc` / loaded `.so` libraries from inside the
    simulator when mocks aren't needed.

### 9. Multi-Target & Cross-Compilation Matrix (`amd64` + `arm64`, Linux + Darwin)
- End-to-end tests cross-compiling `x/llpy2` executables AND `x/llpy2/cpy` extensions for:
  - `arm64-linux` (verified live under `qemu-aarch64` against our cross-compiled free-threaded CPython 3.15.3t!).
  - `arm64-darwin` and `amd64-darwin` (Mach-O `.so` / `.dylib` extensions via `MachoLinker`, verifying Apple ABI
    variadic/struct-return rules and Darwin TLV!).

---

## Long-Term / Blue-Sky Directions

### 10. "Write Once, Execute Four Ways" Across the Whole `paal` Stack
A single typed-Python implementation of a core runtime primitive (e.g., `dict_lookup`, `list_append`, `tcs_push`,
`deopt_materialize`) becomes the **single source of truth** compiled into:
1. Inline MIR inside JITted hot traces (`mir_fast`),
2. Out-of-line preserve-CC native stubs in `CodeMemory` / Vault,
3. Exported C/Python symbols in `_rt.so` (`paal.tools.c.ir` -> AOT), and
4. Memory-safe pure-Python simulation (`Llpy2Simulator`) for unit testing & concurrency fuzzing.

### 11. Zero-Cost Safety Checks & Sanitizer Modes (`--safety=debug|release`)
Compile-time safety mode in `Llpy2Lowerer` emitting:
- Bounds checks on `Array[T, N]` and `Slice[T]`,
- Non-null assertions on `Ref[T]` parameters/returns,
- Signed/unsigned overflow traps (when not using explicit wrapping arithmetic),
- `PyRef` leak counters in debug `_rt` builds — all compiled away to zero instructions in release builds.

### 12. Self-Accelerating `paal` Compiler / Toolchain Hotspots
Use `x/llpy2` + `x/llpy2/cpy` to compile hot pure-Python subsystems of `paal` itself (e.g., `paal.qbe` register
allocator / instruction selection, `paal.asm` encoder, `paal.tools.c` lexer/preprocessor, or `ElfLinker` relocation loops) into
native free-threaded `.so` extensions — staying 100% pure typed Python in the repo with zero external C/C++ build
toolchain!

### 13. First-Class Systems Ergonomics (Keeping the Language Small & Zero-GC)
- **Tagged unions / enums with exhaustive `match`** (compiled directly to `Switch` on discriminant + typed payload
  binding).
- **`defer` statement / inline cleanup sugar** (lightweight one-line RAII without declaring a dedicated guard struct,
  lowering to the exact same cleanup-scope stack as `with`).
- **Inline assembly (`asm(...)`)** hooked directly into `paal.asm` (`amd64` + `arm64` encoders) for rare low-level
  primitives (e.g., `pause`/`yield`, `rdtsc`/`cntvct`, custom trampling/preserve-CC entry stubs in `_rt`) — without
  ever touching an external assembler!
- **`comptime` evaluation blocks** for generating lookup tables (e.g., bytecode metadata tables, CRC/hash tables,
  perfect-hash dispatch tables) directly into `.rodata` during lowering.
