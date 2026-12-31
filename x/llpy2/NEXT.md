# `x.llpy2` - Next Directions, Ideas & Roadmap

> **Context:** Living roadmap for `x/llpy2` after Path A (unified `sema/` IR, generics, ownership/region/NLL checker,
> `std/`, `CpyMirIntrinsicHook`, shared-lib Initial-Exec TLS, and standalone ELF64 binary) and heading into Track A
> (tagged `@enum` + Go-like stdlib) and Track B (middle-language Cython/mypyc hybrid in `x/llpy2/cpy/middle/`).
> See [DESIGN.md](./DESIGN.md) for architecture and measured baselines.

## Current Baseline

- **Strictly layered:** Core `x/llpy2` (`types`, `decls`, `errors`, `cimport`, `sema/`, `backends/`, `std/`, `driver`)
  is 100% CPython-agnostic; `x/llpy2/cpy/` sits cleanly on top.
- **Single typed semantic IR (`x/llpy2/sema/`):** `SemaBuilder` (PEP 695 + classic generics, type inference,
  `ty: type[T]` compile-time params, `spec=` dead-arm pruning, `with` RAII) -> `OwnershipChecker` (affine moves,
  lexical regions, backward-liveness NLL borrow exclusivity) -> `SModule`.
- **Four backends (`x/llpy2/backends/`):** `CirEmitter` (AOT ELF64 / Mach-O + `pic=True` Initial-Exec `GOTTPOFF` TLS),
  `MirEmitter` (direct `paal.mir` with `MirIntrinsicHook` + `exact=` folding), `IrToMirEmitter`, and `Llpy2Simulator`
  (Mini-Miri heap + scope + bounds checks).
- **Verified baselines (14/14 tests, 0 `mypy`/`ruff`/`flake8` issues):**
  - 5.8 KB (5,936 B) standalone native ELF64 binary (`Arena` + `Vec` + `HashMap` + `Slice` + generics + `match` +
    atomics, zero CPython) matching `Llpy2Simulator` bit-for-bit.
  - `CpyMirIntrinsicHook` emitting `paal.cpy.ops.*` MIR macros + `exact=` `ob_type` folding -> `legalize` ->
    `CodeMemory` (~184 us/fn cached `SModule -> MirEmitter`, ~326 us/fn `build_sema`).
  - Free-threaded 3.15.3t `.so` combining `Vec`/`HashMap`/`Arena`, affine `PyRef`, and 4-thread isolated
    `thread_local`, built from a 42.6 KB JSON ABI snapshot (~2.9 ms reload vs ~2.5 s live `<Python.h>` parse).

---

## Active Now (Round 4)

### 1. Tagged Unions (`@enum`), Exhaustive `match` & Go-Like Native Stdlib
- `@enum` with unit & payload variants, generic `@enum` (`Option[T]`, `Result[T, E]`), automatic affine/borrow
  propagation from variant payloads, C-ABI `{u32 _tag; union { ... } _payload}` layout across `CirEmitter`,
  `MirEmitter`, and `Llpy2Simulator`, and compile-time exhaustive `match` with payload destructuring + affine move.
- Go-like native stdlib in `x/llpy2/std/`: `Option[T]`, `Result[T, E]`, `Str` + `StrBuf`, `File` (POSIX fd with RAII
  `close` + `Result`), `SpinMutex` + `SpinGuard`, and `OsThread` (`pthread_create`/`pthread_join`).

### 2. Middle-Language Layer (`x/llpy2/cpy/middle/`)
- `@middle` hybrid static/dynamic Python compiler in a Guicey, decomposed subpackage (`spec`, `types`, `capi`,
  `refscope`, `lowering`, `compiler`).
- Automatic owned `PyRef` lifecycle + deterministic zero-leak `Py_DecRef` unwinding on exceptions and reassignments,
  automatic `i64`/`f64`/`bool_` <-> `object` boxing/unboxing, `list`/`dict`/`@pyclass` direct-offset fast paths with
  dynamic fallbacks, `raise` translation, and exact `sys.getrefcount` verification on happy and throwing paths.

---

## Near-Term Engineering Directions

### 3. Decompose Early Monoliths into Guicey Ctor-DI Collaborators
Apply the same small-module, explicit-DI discipline used in `x/llpy2/cpy/middle/` back onto the Round-3 core files:
- Split `x/llpy2/sema/builder.py` (~2370 LOC) into a `sema/build/` subpackage: `stmts.py`, `exprs.py`, `calls.py`,
  `monomorph.py`, `patch.py`, and thin orchestrator `builder.py` (each <= 450 LOC, explicit ctor-injected deps).
- Split `x/llpy2/sema/checker.py` (~1137 LOC) into `sema/check/`: `affine.py` (move/consume/leak), `regions.py`
  (lexical depth + pointer provenance), `borrows.py` (backward-liveness NLL), and `checker.py` facade.
- Eliminate the module-global `_AST_CACHE` in `sema/generics.py` by injecting an explicit `AstSourceCache` collaborator
  (optional instance passed through `Llpy2Compiler` — zero process-global mutable state!).
- Split `backends/sim.py` into `sim/memory.py` (Mini-Miri allocator + bounds/UAF/scope regions) and `sim/eval.py`.
- Move backend/sema/cpy tests into `tests/` subpackages nearest to their code (`sema/tests/`, `backends/tests/`,
  `std/tests/`, `cpy/tests/`).

### 4. Drop-In `paal/llpy` Replacement & `SModule` Caching
- Inject an explicit `SModuleCache` into `Llpy2Compiler` so JIT inline emission skips AST parsing, monomorphization,
  and ownership checking (~184 us/fn re-emit on cached `SModule`).
- Add preserve-CC native stub lowering (matching `paal/llpy/preserve.py`) and Vault symbol-relocation operands in
  `MirEmitter`.
- Port 2-3 hot `paal/llpy` helpers (`PyList` fast path, `PyDict` lookup, rich comparisons) side-by-side onto
  `x/llpy2` + `CpyMirIntrinsicHook`, diffing emitted machine code and JIT compile time.

### 5. First Real `paal/_rt` Module Ports & ABI Snapshot CLI
Because `x/llpy2` emits standard C-ABI `.o` objects, `_rt` can migrate one translation unit at a time:
- **Wave 1:** Replace `layout.cc` (~800 LOC) with a stamped `python -m x.llpy2.cimport` CLI emitting `.abi.json` +
  `.pyi` stubs (fingerprinted by Python version, `Py_GIL_DISABLED`, `sizeof(PyObject)`, target triple); port
  `words.cc`, `codememory.cc`, `virtpool.cc`, and `reclaim.cc` (now unblocked by Initial-Exec TLS!).
- **Richer `x/llpy2/cpy` glue:** default args & keyword args (`METH_FASTCALL | METH_KEYWORDS`), `bytes`/`str`/
  `Py_buffer` with affine `PyBufferGuard`, writable `@pyprop.setter`, sequence/mapping/call/repr/iter slots,
  `Py_tp_traverse`/`Py_tp_clear` GC protocol, and PEP-3121 per-module state (`PyModule_GetState`).

---

## Middle-Language Evolution Ideas (`x/llpy2/cpy/middle/`)

### 6. Growing `@middle` from Prototype into a Real Cython/mypyc Killer
- **Static `@mclass` (mypyc-style compiled classes):** Python classes whose fields live in an unboxed C struct right
  after `PyObject_HEAD` (`i64`, `f64`, `bool_`, `Vec[T]`, or owned `PyRef` slots), with vtable-style direct C calls
  between `@middle` functions when the receiver type is statically known, and standard Python attribute/method access
  from interpreted callers!
- **Type narrowing & guarded specialization:** Recognize `isinstance(x, int)` / `isinstance(x, MyClass)` / `x is None`
  inside `if` blocks and narrow the local's `MiddleType` inside the true branch — turning dynamic dispatch into direct
  unboxed loads/calls with zero boilerplate!
- **Iterators & comprehensions without temporary lists:** Lower `for x in xs:` on `list` into an index loop over
  `ob_item` with length re-check (or `PyIter_Next` on arbitrary iterables), and lower `[f(x) for x in xs]` into
  pre-sized `PyList_New(n)` + `PyList_SET_ITEM` (stealing the owned ref directly with zero extra incref/decref!).
- **Try / except / finally in `@middle`:** Catch specific Python exceptions (`except ValueError:`) via
  `PyErr_ExceptionMatches`, run `finally:` blocks on both normal and error unwind paths via `OwnedRefScopeTracker`, and
  support `with py_ctx as x:` (`__enter__`/`__exit__`) alongside zero-cost native `with Vec.new() as v:`.
- **Keyword calls & default args:** Lower `fn(a, key=val)` via `PyObject_Vectorcall` with a static `.rodata`
  `kwnames` tuple, plus cached interned attribute-name `PyUnicode` objects stored in PEP-3121 module state (zero
  per-call `PyUnicode_FromString` allocation on `obj.attr`!).
- **Borrowed-ref optimization pass:** Track when an `object` local or argument is provably kept alive by a caller
  frame or non-mutating container so read-only loops skip redundant `Py_INCREF`/`Py_DECREF` traffic (a classic
  mypyc/Cython hotspot, especially under free-threaded 3.15t where biased-refcount misses touch atomics!).
- **Self-accelerating `paal` itself:** Compile pure-Python hotspots in `paal` (e.g. `paal.qbe` regalloc / isel,
  `paal.asm` instruction encoder, `paal.tools.c` lexer/preprocessor, `ElfLinker` relocation pass) as `@middle` /
  `@pyfunc` extensions — keeping the whole repo 100% pure Python with zero external C/C++ compiler!

---

## Go-Like Native Language & Systems Ideas (`x/llpy2` + `x/llpy2/std/`)

### 7. Making Standalone Native Binaries Awesome (Small Go in Python Syntax)
- **Error-propagation sugar (`try_ok` / `?`-style unwrap):** Early-return `Result.ERR(e)` with automatic RAII cleanup
  of all live affine locals (`File`, `Vec`, `StrBuf`, `Arena`, `SpinGuard`).
- **`defer` statement:** Lightweight single-line scoped cleanup (`defer close(fd)`) lowering directly onto the existing
  `SWith` / cleanup-scope stack without defining a dedicated guard struct.
- **Formatting & IO ergonomics:** `Fmt` / `StrBuf.write_fmt(...)`, `BufReader` / `BufWriter`, `Args` (`argc`/`argv`
  as `Slice[Str]`), `Env`, `Dir`, `Time` (`clock_gettime`), `Subprocess`, and `TcpListener`/`TcpStream` sockets —
  making it trivial to write 10-30 KB native CLI tools, linters, servers, and build utilities in typed Python!
- **Structured concurrency & Channels:**
  - Bounded MPMC `Channel[T]` built on `SpinMutex` / futex (`FUTEX_WAIT`/`FUTEX_WAKE` on Linux, `ulock` on Darwin) +
    ring buffer.
  - Scoped thread pools (`with ThreadScope.new() as scope:`) where static region rules guarantee borrowed slices/arenas
    stay alive until all child threads join before the scope exits (safe shared-memory parallelism without GC or Arc!).
  - **`Send` / `Sync` marker traits on `@struct`:** Statically prevent non-`Send` borrows or raw `PyObj` handles from
    crossing `OsThread.spawn(...)` boundaries!
- **Interfaces / Trait objects (Go-style fat pointers):** Tiny `{data: Ptr[void], vtable: Ptr[VTable]}` dynamic
  dispatch (`@protocol` / `Dyn[Reader]`) built on top of our existing `FnPtr` + `.rodata` static vtables — giving
  Go-style `Reader`/`Writer` polymorphism with zero inheritance hierarchy and zero heap allocation when borrowed!
- **Optional tiny pluggable allocator interface (`Allocator`):** Pass `Arena` or `SystemAllocator` or `BumpAllocator`
  (Zig-style!) into `Vec[T]` / `HashMap[K, V]` / `StrBuf` so request-scoped servers allocate everything inside one
  request `Arena` and reset in O(1) with zero `free()` calls!
- **Lightweight stackful coroutines / M:N goroutines (blue-sky!):** Because we own `paal.asm` (`amd64` + `arm64`), a
  tiny 30-instruction assembly context-switch (`swapcontext`) + segmented/pooled stacks + `epoll`/`kqueue` poller +
  `Channel[T]` gives a real Go-style `go(fn)` runtime in <1500 LOC of pure `x/llpy2`!

---

## Ownership, Regions & Static Analysis Ideas

### 8. Pushing Zero-Annotation Safety Further
- **Two-phase borrows & field-splitting:** Allow disjoint struct field borrows (`a = addr_of(s.x); b = addr_of(s.y)`)
  and `v.push(v.len())` (two-phase method receiver borrow) without false positives.
- **Explicit region escape hatch (`@unsafe` blocks):** Clearly fence raw pointer casts / `extern_fn` FFI inside
  `with unsafe():` blocks while keeping safe `std` / `_rt` / `@middle` code strictly checked by default.
- **Optional debug sanitizer mode (`--safety=debug|release`):** Emit `Slice`/`Array` bounds traps, non-null `Ref`
  checks, signed overflow traps, and `PyRef` leak counters in debug builds; compile to zero instructions in release.
- **Static effect annotations (`@nogil`, `@noalloc`, `@pure`, `@noexcept`):**
  - `@noalloc`: statically verify a hot `_rt` or JIT helper never calls `malloc`/`realloc` (great for signal handlers,
    QSBR reclaim paths, and deopt frames!).
  - `@pure`: let `paal.tools.c.ir` / `paal.mir` CSE/GVN hoist calls automatically.

---

## Compiler, Backend, Debugging & Verification Ideas

### 9. Shared IR, Multi-Target, DWARF & Simulator Power-Ups
- **IR optimizations:** `mem2reg` SSA promotion for stack locals, `IrBlock.cold` propagation into QBE, sibling
  tail-call lowering for interpreter/deopt loops (`deopt_vm.cc`), and `comptime` blocks emitting precomputed tables
  (CRC, perfect hashes, bytecode dispatch tables) directly into `.rodata`.
- **Inline assembly via `paal.asm`:** First-class `asm(...)` hooked directly into `paal.asm` (`amd64` + `arm64`) for
  rare primitives (`pause`/`yield`, `rdtsc`/`cntvct`, custom preserve-CC trampolines, coroutine `swap_stack`) with
  zero external assembler!
- **Source-level DWARF for `.py` files:** Thread `SourceSpan` (`filename`, `lineno`, `col_offset`) from `SModule` ->
  `DbgLoc` -> `paal.qbe` -> `paal.asm` so `gdb`, `lldb`, and `perf` resolve stack frames directly to `llpy2` `.py`
  lines!
- **General-Dynamic TLS, Mach-O TLV & Cross-Compilation Matrix:** Add `TLSGD`/`TLSDESC` alongside Initial-Exec
  `GOTTPOFF` in `paal/tools/c`, Mach-O TLV in `MachoLinker`, and CI tests cross-compiling both standalone binaries and
  3.15.3t `.so` extensions for `arm64-linux` (verified under `qemu-aarch64`) and `arm64-darwin`.
- **Mini-Miri & Mini-Loom in `backends/sim/`:**
  - Per-byte uninitialized-memory bitmask catching reads of uninitialized stack/padding bytes.
  - Deterministic concurrency interleaving explorer (mini-Loom) inserting yield points around every `atomic_*` op to
    exhaustively test lock-free `_rt` algorithms (QSBR, `SpinMutex`, MPMC channels)!
  - Optional `ctypes` auto-bridge for calling real `libc` / `.so` symbols from inside the simulator.
- **Hot-reloadable native modules (`llpy2.watch` / dev loop):** Recompile a changed `@middle` / `@pyfunc` `.py` file
  into a fresh `.so` / `CodeMemory` slab in milliseconds using the cached ABI snapshot for instant native iteration.
- **Optional WASM32 backend (far horizon):** Because `SModule` is completely clean and CPython-free, emitting WebAssembly
  from `SModule` would let the exact same typed-Python `@struct`/`@enum`/`Vec`/`Arena` code run in browsers or WASI
  sandboxes too.
