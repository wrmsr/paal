# `x.llpy2` - Next Directions, Ideas & Roadmap

> **Context:** Living roadmap for `x/llpy2` after Path A (unified `sema/` IR, generics, ownership/region/NLL checker,
> `std/`, `CpyMirIntrinsicHook`, shared-lib Initial-Exec TLS, standalone ELF64 binary), Round 4 (tagged `@enum` +
> Go-like stdlib + `@middle` Cython/mypyc hybrid), Round 5 (Guicey decomposition, injectable `AstSourceCache`, zero
> mutable globals, colocated test suites), and Round 6 (`paal/llpy` drop-in readiness & `paal/_rt` wave-1 shadow
> readiness, zero modifications to `paal/llpy` or `paal/_rt`).
> See [DESIGN.md](./DESIGN.md) for architecture and measured baselines.

## Current Baseline

- **Strictly layered & Guice-decomposed:** Core `x/llpy2` (`types`, `decls`, `enums`, `errors`, `cimport/`,
  `sema/{astcache,modcache,enums,generics,nodes,types,build/,check/}`, `backends/{cir/,mir/,sim/,ir2mir}`, `std/`,
  `driver`) is 100% CPython-agnostic with zero mutable module-level globals;
  `x/llpy2/cpy/{types,mirintrinsics,glue/,middle/}` sits cleanly on top.
- **Single typed semantic IR (`x/llpy2/sema/`):** `SemaBuilder` (`sema/build/`, injectable `AstSourceCache` +
  `SModuleCache`, PEP 695 + classic generics, type inference, `ty: type[T]` compile-time params, `spec=` dead-arm
  pruning, `with` RAII, tagged `@enum`) -> `OwnershipChecker` (`sema/check/`: affine moves, lexical regions,
  backward-liveness NLL borrow exclusivity) -> `SModule`.
- **Four backends (`x/llpy2/backends/`):** `CirEmitter` (`backends/cir/`, AOT ELF64 / Mach-O + `pic=True`
  Initial-Exec `GOTTPOFF` TLS), `MirEmitter` (`backends/mir/`, direct `paal.mir` with `MirIntrinsicHook`, `exact=`
  folding, `CALL_CC_PRESERVE_{GPR,ALL}`, `PreserveWrapperCache`, and Vault `GlobalSym` / `sym_resolver` operands),
  `IrToMirEmitter`, and `Llpy2Simulator` (`backends/sim/`, Mini-Miri heap + scope + bounds checks).
- **Verified baselines (39/39 tests across colocated `tests/` subpackages, 0 `mypy`/`ruff`/`flake8` issues):**
  - 5.8 KB (5,936 B) standalone native ELF64 binary (`Arena` + `Vec` + `HashMap` + `Slice` + generics + `match` +
    atomics, zero CPython) matching `Llpy2Simulator` bit-for-bit.
  - Tagged `@enum` + exhaustive `match` + Go-like stdlib (`Option`, `Result`, `Str`/`StrBuf`, `File`, `SpinMutex`,
    `OsThread`) verified across Simulator, AOT ELF64, and MIR fast-path.
  - `@middle` hybrid static/dynamic Python extension compiler (`x/llpy2/cpy/middle/`) with refcount-exact unwinding
    and `list`/`dict`/`@pyclass` fast paths.
  - **`paal/llpy` drop-in readiness (`test_llpy_parity.py`, `test_jit_adapter.py`):** injectable `SModuleCache`, full
    `CpyMirIntrinsicHook` (`paal.cpy.ops.*` stackrefs + `cpy_casb` + `cpy_mutex_{trylock,unlock}` + `cpy_f64_bits`),
    `PreserveWrapperCache` (amd64 + arm64 + relocatable PC-relative), Vault `GlobalSym('$__pt')` passthrough,
    `Llpy2JitAdapter` (`exact_type_addr` + transitive nested `exact=` folding + `ScalarConst` arg specialization +
    `CStrPinPool`), single-flight `Llpy2StubRegistry` (sharing `StubMemoryStore`), and side-by-side live parity ports
    of `list_item_fast_inline` and `try_int64` against real `paal/llpy`.
  - **`paal/_rt` drop-in readiness (`test_rt_readiness.py`, `test_multi_tu.py`):** fingerprinted `.abi.json` + `.pyi`
    CLIs (`python -m x.llpy2.cimport` and `python -m x.llpy2.cpy --profile glue|rt|middle`), `METH_FASTCALL |
    METH_KEYWORDS` + defaults + `PyCStr`, affine `PyBufferGuard`, writable `@pyprop.setter`, `@pyclass` protocol &
    GC slots (`__repr__`/`__call__`/`__len__`/`__getitem__`/`__setitem__`/`__iter__`/`__next__`/`__traverse__`/
    `__clear__`), PEP-3121 per-module state, live Wave-1 shadow ports (`ShadowRawWords`, `ShadowCodeMemory`,
    `ShadowVirtPool`), and full 4-way multi-TU `.o` linking (`@rt_helper`, `compile_tu`, `compile_registry_tu`,
    `link_tus`) verified across `{paal.tools.c, host cc} x {ElfLinker, host cc -shared}`.
  - Automated architectural hygiene suite (`x/llpy2/tests/test_hygiene.py`) enforcing zero mutable module globals,
    zero `cpy` imports in core `x/llpy2`, `AstSourceCache` isolation, and constructor-DI collaborator wiring.

---

## Completed Milestones (Rounds 4-6)

### 1. [DONE] Tagged Unions (`@enum`), Exhaustive `match` & Go-Like Native Stdlib
- `@enum` with unit & payload variants, generic `@enum` (`Option[T]`, `Result[T, E]`), automatic affine/borrow
  propagation from variant payloads, C-ABI `{u32 _tag; union { ... } _payload}` layout across `CirEmitter`,
  `MirEmitter`, and `Llpy2Simulator`, and compile-time exhaustive `match` with payload destructuring + affine move.
- Go-like native stdlib in `x/llpy2/std/`: `Option[T]`, `Result[T, E]`, `Str` + `StrBuf`, `File` (POSIX fd with RAII
  `close` + `Result`), `SpinMutex` + `SpinGuard`, and `OsThread` (`pthread_create`/`pthread_join`).

### 2. [DONE] Middle-Language Layer (`x/llpy2/cpy/middle/`)
- `@middle` hybrid static/dynamic Python compiler in a Guicey, decomposed subpackage (`spec`, `types`, `capi`,
  `refscope`, `exprs`, `lowering`, `compiler`).
- Automatic owned `PyRef` lifecycle + deterministic zero-leak `Py_DecRef` unwinding on exceptions and reassignments,
  automatic `i64`/`f64`/`bool_` <-> `object` boxing/unboxing, `list`/`dict`/`@pyclass` direct-offset fast paths with
  dynamic fallbacks, `raise` translation, and exact `sys.getrefcount` verification on happy and throwing paths.

### 3. [DONE] Decompose Early Monoliths into Guicey Ctor-DI Collaborators
- Decomposed `sema/builder.py` -> `sema/build/` (`builder`, `calls`, `exprs`, `intrinsics`, `patch`, `registry`,
  `stmts`, `typeann`), `sema/checker.py` -> `sema/check/` (`checker`, `exprs`, `liveness`, `rules`, `state`),
  `backends/{cir,mir,sim}.py` -> `backends/{cir,mir,sim}/`, and `cpy/glue.py` -> `cpy/glue/` (`abi`, `boxing`,
  `builder`, `compiler`, `pyclass`).
- Eliminated module-global `_AST_CACHE` in `sema/generics.py` via constructor-injected `AstSourceCache`
  (`sema/astcache.py`) wired through `Llpy2Compiler`, `SemaBuilder`, `Llpy2Simulator`, and `MiddleExtensionCompiler`.
- Decoupled `SIntrinsicSpec` into `sema/nodes.py`, renamed `cpy/mir_intrinsics.py` -> `cpy/mirintrinsics.py`,
  relocated tests nearest to code (`sema/tests/`, `backends/tests/`, `std/tests/`, `cpy/tests/`, `cpy/middle/tests/`,
  `tests/`), and added `x/llpy2/tests/test_hygiene.py`.

---

## Near-Term Engineering Directions

### 4. [READY FOR SWITCHOVER] Drop-In `paal/llpy` Replacement & `SModule` Caching
Built and verified side-by-side inside `x/llpy2` (without switching `paal/llpy` yet):
- Constructor-injected `SModuleCache` (`x/llpy2/sema/modcache.py`) wired into `Llpy2Compiler` so warm MIR fast-path
  compilation and `emit_mir_inline` skip AST parsing, monomorphization, and ownership checking.
- Preserve-CC calls (`CALL_CC_PRESERVE_GPR`, `CALL_CC_PRESERVE_ALL` on `extern_fn`), constructor-DI
  `PreserveWrapperCache` (`x/llpy2/backends/mir/preserve.py`, amd64 + arm64 + PC-relative relocatable), `sym_resolver`
  / `cstr_pinner`, and Vault `GlobalSym` / `Value` target passthrough in `MirEmitter`.
- Full `paal.cpy.ops.*` + `cpy_casb` + `cpy_mutex_{trylock,unlock}` + `cpy_f64_bits` in `CpyMirIntrinsicHook`,
  verified via live differential parity ports of `list_item_fast_inline` and `try_int64` in
  `x/llpy2/cpy/tests/test_llpy_parity.py`.
- **`x/llpy2/cpy/jit/` drop-in adapter (`test_jit_adapter.py`):** `Llpy2JitAdapter` (`compile_ast` + `emit_inline`
  accepting `(Value, MType)` tuples, `ScalarConst` arg folding into `spec=`, `exact_type_addr` validation + transitive
  nested `exact=` propagation, `CStrPinPool`) and `Llpy2StubRegistry` (single-flight `StubMemoryStore` coordination,
  recursive sub-stubs, preserve-CC integration, cycle detection).
- **Remaining for actual switchover:** port remaining `paal/llpy/lib/*.py` helpers when ready to flip `paal/hir` &
  `paal/rote`.

### 5. [READY FOR WAVE-1 SWITCHOVER] `paal/_rt` TU Readiness & ABI Snapshot CLI
Built and verified side-by-side inside `x/llpy2` (without touching `paal/_rt` yet):
- `x/llpy2/cimport/` subpackage with `AbiFingerprint` (`target`, `python_version`, `py_version_hex`,
  `py_gil_disabled`, `sizeof_pyobject`, `struct_sizes`), fail-closed verification, and both `python -m x.llpy2.cimport`
  and `python -m x.llpy2.cpy --profile glue|rt|middle` CLIs emitting `.abi.json` + `.pyi` stubs.
- Full `x/llpy2/cpy/glue/` surface for real `_rt` extensions: `METH_FASTCALL | METH_KEYWORDS`, default args,
  `PyCStr` C-string marshaling, affine `PyBufferGuard` (`Py_buffer`), writable `@pyprop.setter` / `@pysetter`,
  `@pyclass` protocol slots (`__repr__`, `__call__`, `__len__`, `__getitem__`, `__setitem__`, `__iter__`, `__next__`),
  GC protocol (`@pyclass(gc=True)`, `__traverse__`, `__clear__`, `PyObject_GC_UnTrack`), and PEP-3121 per-module state
  (`state_struct`, `m_size`, `m_traverse`, `m_clear`, `m_free`, `module_exec`, `Py_mod_multiple_interpreters`).
- Verified Wave-1 shadow ports (`ShadowRawWords`, `ShadowCodeMemory`, `ShadowVirtPool`) against live `paal._rt` in
  `x/llpy2/cpy/tests/test_rt_readiness.py`.
- **Multi-TU `.o` bridge (`x/llpy2/cpy/glue/tu.py`, `test_multi_tu.py`):** `@cpy.rt_helper`, `@cpy.pyclass(spec_name=...)`,
  `PyExtensionCompiler.compile_tu()`, `compile_registry_tu()` (exact `paal/_rt/_registry.c` ABI), `link_tus()`, and
  `CompiledTu.emit_c_header()`, verified across all 4 hybrid compiler x linker combinations (`paal.tools.c` & host
  `cc -c -fPIC` paired with both `ElfLinker` and host `cc -shared`).
- **Remaining for actual switchover:** wire the build script (`setup.py` / `Makefile`) whenever ready to swap a real
  `_rt` TU.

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
