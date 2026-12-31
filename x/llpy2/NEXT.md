# `x.llpy2` — Next Directions & Roadmap (Near / Mid / Long Term)

> **Context:** Snapshot of where `x/llpy2` stands after Path A (unified typed semantic IR, compile-time generics,
> zero-annotation ownership/region/NLL borrow checker, `x/llpy2/std/`, `CpyMirIntrinsicHook`, shared-library
> Initial-Exec TLS, and standalone native ELF64 proving ground). See [DESIGN.md](./DESIGN.md) for architecture and
> measured numbers.

## Current Baseline (Already Working & Tested)

- **Strictly layered architecture:** Core `x/llpy2` (`types`, `decls`, `errors`, `cimport`, `sema/`, `backends/`,
  `std/`, `driver`) is 100% CPython-agnostic; `x/llpy2/cpy` (`PyObj`, affine `PyRef`, `@pyfunc`, `@pyclass`,
  `@pymethod`, `@pyprop`, `PyExtensionGlueBuilder`, `PyExtensionCompiler`, `CpyMirIntrinsicHook`) sits cleanly on top.
- **Single unified typed semantic frontend (`x/llpy2/sema/`):**
  - `SemaBuilder` parses (cached ASTs), infers & monomorphizes PEP 695 `[T]` and classic `TypeVar` generics,
    handles compile-time `ty: type[T]` parameters (`arena.alloc(Point)`), prunes `spec=` dead arms, lowers `with`
    RAII scopes, and emits a single typed `SModule`.
  - `OwnershipChecker` enforces compile-time affine move/consume/leak safety (`OwnershipError`), lexical region &
    scope-escape safety (`RegionError`), and backward-liveness NLL borrow exclusivity (`BorrowError`) with zero
    lifetime annotations.
- **Four thin backends consuming the exact same `SModule` (`x/llpy2/backends/`):**
  1. **AOT Native ELF64 / Mach-O** (`CirEmitter` -> `paal.tools.c.ir` -> `QbeCodeGenerator` -> `ElfLinker` /
     `MachoLinker`, including `pic=True` Initial-Exec `GOTTPOFF` + `DF_STATIC_TLS` for real `thread_local` in
     `dlopen()`-ed free-threaded `.so` extensions).
  2. **Direct `SModule` -> `paal.mir` fast-path** (`MirEmitter`: pluggable `MirIntrinsicHook`, callsite `exact=`
     static-type folding, `likely()`/`unlikely()` -> `cold=True`, `ScalarConst` vs `Const`; ~184 us/fn from cached
     `SModule`, ~600 us/fn uncached vs ~847 us/fn via `CirEmitter -> passes -> IrToMirEmitter`).
  3. **Shared IR -> `paal.mir`** (`CirEmitter` -> `paal.tools.c.ir.passes` -> `IrToMirEmitter`).
  4. **Pure-Python ABI Simulator / Mini-Miri** (`Llpy2Simulator`: bit-exact C ABI via `LayoutCalculator`, built-in
     heap tracker catching UAF, double-free, invalid-free, OOB, NULL, and use-after-scope).
- **Zero-GC generic standard library (`x/llpy2/std/`):**
  - `Slice[T]` (`@struct(borrow=True)`), `Vec[T]` (`@struct(affine=True)`), `HashMap[K, V]` (`@struct(affine=True)`
    with explicit `u8` state tags supporting sentinel-edge keys `0` and `-1`), and `Arena` (`@struct(affine=True,
    region=True)` monotonic region allocator).
- **Proven across all three Path A targets (14/14 tests passing, 0 `mypy`/`ruff`/`flake8` issues):**
  - **Standalone Go-like native ELF64 binary (zero CPython):** 5.8 KB (5,936 B) running `Arena` + `Vec` + `HashMap` +
    `Slice` + generics + `match` + atomics, verified bit-for-bit against `Llpy2Simulator`.
  - **`paal/llpy` JIT parity:** `CpyMirIntrinsicHook` emitting `paal.cpy.ops.*` MIR macros + `exact=` folding ->
    `paal.cpy.pipeline.legalize` -> `CodeMemory` live execution with exact refcounts.
  - **Free-threaded CPython 3.15.3t `.so` extension:** `RawWords`, `MiniThreadCodeState` + `MiniActiveCodeGuard`,
    affine `PyRef`, `Vec`/`HashMap`/`Arena`, AND 4-thread isolated `thread_local` (`GOTTPOFF` + `DF_STATIC_TLS`),
    built from a 42.6 KB JSON ABI snapshot (~2.9 ms reload vs ~2.5 s live `<Python.h>` parse).

---

## Near-Term Directions (Concrete Next Milestones)

### 1. Real Side-by-Side Port of a `paal/llpy` Helper + `SModule` Caching
Goal: Prove drop-in JIT replacement of `paal/llpy` on real hot helpers with zero compile-time regression.
- **Cache unspecialized/monomorphized `SModule`s on `@fn` / compiler:** Re-emitting `MirEmitter.emit_inline` from a
  cached `SModule` takes ~184 us/fn (and skips redundant AST parsing + ownership checking on every JIT compile!).
- **Preserve-CC stubs & Vault relocations:** Support `paal/llpy/preserve.py`-style preserve-CC native stubs and
  symbol-backed Vault relocation operands cleanly in `MirEmitter`.
- **Side-by-side benchmark:** Port 2-3 hot `paal/llpy` helpers (`PyList` fast path, `PyDict` lookup, rich comparisons)
  to `x.llpy2` + `CpyMirIntrinsicHook` and diff emitted QBE/machine code and JIT compile latency against `paal/llpy`.

### 2. First Real `paal/_rt` Module Port & Richer `x/llpy2/cpy` Interop
Goal: Start retiring C++ translation units in `paal/_rt/` one module at a time (standard C-ABI `.o` files link right
alongside remaining `.cc` objects!).
- **Wave 1 candidates:** `layout.cc` (~800 LOC, eliminated by `cimport` JSON ABI snapshots + ABI fingerprint check),
  `words.cc` (`RawWords`), `codememory.cc`, `virtpool.cc`, and `reclaim.cc` (now unblocked by Initial-Exec TLS!).
- **Richer `x/llpy2/cpy` glue:** default args & keyword args (`METH_FASTCALL | METH_KEYWORDS`), `bytes`/`str`/
  `Py_buffer` with affine RAII `PyBufferGuard`, writable `@pyprop.setter`, sequence/mapping/call/repr slots, and
  per-module state (`PyModule_GetState`).
- **Build-time ABI snapshot CLI (`python -m x.llpy2.cimport`):** emit stamped `.abi.json` + `.pyi` stubs with ABI
  fingerprints (`sys.version_info`, `Py_GIL_DISABLED`, `sizeof(PyObject)`, target triple) safe for `lite` startup.

### 3. Tagged Unions (`@enum` / `Result[T, E]` / `Option[T]`) & Exhaustive `match`
Goal: Unlock idiomatic error handling and Go/Rust-style data modeling across both `_rt` and standalone native binaries.
- Discriminated tagged unions compiled directly to `{tag: u8/u32, payload: union}` with zero heap allocation.
- Exhaustive `match` pattern matching with typed payload binding (and `Option[T]` / `Result[T, E]` in `x/llpy2/std/`).
- Optional `?`-like / `try_unwrap` sugar paired with affine `PyRef` / `Vec` RAII cleanup on early error return.

### 4. Small Go-Like Native Stdlib (`x/llpy2/std/` Expansion)
Goal: Make standalone zero-CPython native binaries genuinely useful for small CLI tools, benchmarks, and compiler
utilities — reusing the exact same language and ownership/region guarantees built for `_rt`.
- **`Str` / `StrBuf`** (`Slice[u8]` UTF-8 borrowed view + owned affine UTF-8 builder with formatting).
- **`File` / `BufReader` / `BufWriter` / `os`** (thin POSIX fd wrappers with affine RAII close + `Arena`-allocated
  scratch buffers).
- **Concurrency primitives:** `Mutex[T]` + affine `LockGuard`, `Channel[T]`, and `Thread` (`pthread_create` wrapper
  with static sendability checks preventing non-thread-safe borrows from crossing thread boundaries).

---

## Mid-Term Directions

### 5. "Middle Language" Layer (Cython / mypyc-Style Hybrid over `x/llpy2/cpy`)
Goal: Let static `x/llpy2` functions seamlessly mix native typed code with dynamic CPython objects (`PyObj` / `PyRef`)
using automatic refcount management and clean exception propagation.
- Automatic `PyRef` insertion / affine tracking for dynamic Python calls inside `@cpy.pyfunc` / `@cpy.pyclass`.
- Fast-path specialization when an argument matches a known `@cpy.pyclass` or built-in type (`int`/`float`/`list`/
  `dict`), falling back cleanly to CPython C-API calls.
- Self-accelerating hot pure-Python subsystems inside `paal` itself (`paal.qbe`, `paal.asm`, `paal.tools.c`, linkers)
  without any external C/C++ build toolchain!

### 6. General-Dynamic TLS, Mach-O TLV & Multi-Target Cross-Compilation Matrix
- Add General-Dynamic TLS (`TLSGD` / `TLSDESC`) alongside Initial-Exec (`GOTTPOFF` + `DF_STATIC_TLS`) in
  `paal/tools/c` for `.so` libraries that shouldn't consume static TLS slots, plus Mach-O TLV in `MachoLinker`.
- End-to-end cross-compilation tests for `arm64-linux` (verified under `qemu-aarch64` against cross-compiled 3.15.3t)
  and `arm64-darwin` / `amd64-darwin`.

### 7. Shared IR Passes, DWARF Source Info & Simulator Power-Ups
- **IR passes:** `mem2reg` SSA promotion for stack locals, `IrBlock.cold` propagation into QBE, sibling tail-call
  lowering for interpreter/deopt loops (`deopt_vm.cc`).
- **Source-level DWARF:** thread `SourceSpan` (`filename`, `lineno`, `col_offset`) from `SModule` -> `DbgLoc` ->
  `paal.qbe` -> `paal.asm` so `gdb`/`lldb`/`perf` point directly at `x/llpy2` `.py` lines.
- **Mini-Miri power-ups in [sim.py](file:///work/git/x/llpy2/backends/sim.py):** per-byte uninitialized-memory
  detection, deterministic concurrency interleaving fuzzer (mini-Loom) around `atomic_*` ops, and optional `ctypes`
  auto-bridging for `extern_fn`.
- **Debug safety mode (`--safety=debug|release`):** compile-time toggle emitting `Slice`/`Array` bounds checks,
  non-null `Ref` checks, and `PyRef` leak counters in debug builds, zero-cost in release builds.

### 8. Systems Ergonomics (`defer`, `comptime`, Inline `paal.asm`)
- Lightweight `defer` statement lowering to the existing RAII cleanup scope stack.
- `comptime` blocks generating lookup / dispatch tables directly into `.rodata`.
- First-class inline assembly hooked directly into `paal.asm` (`amd64` + `arm64`) for rare low-level primitives
  (`pause`/`yield`, `rdtsc`/`cntvct`, custom preserve-CC trampolines) with zero external assembler.
