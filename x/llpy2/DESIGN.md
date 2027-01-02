# `x.llpy2` — Unified Low-Level Typed Python Compiler (Design Braindump & Exploration)

> **Status:** Early ground-breaking prototype & design exploration.
> **Non-goal:** Never transpile to C source text. `x.llpy2` lowers typed Python ASTs **directly** into `paal.tools.c.ir`
> (our typed SSA IR) and feeds `paal.qbe` + `paal.asm` + `paal.tools.c.link` (for AOT) and `paal.mir` (for JIT inlining).

## 1. The Thesis: One Language, One IR, Three Jobs

Today `paal` maintains two separate low-level worlds — plus hand-written glue connecting them:

1. **`paal/llpy`** (JIT-inlined + stub-compiled typed Python -> `paal.mir`):
   - Great for lifting CPython internals into HIR/MIR with compile-time specialization (`spec=`, `exact=`), cold-block
     placement, and CPython MIR macros (`Incref`/`Decref`/`SrNew`/`SrClose`).
   - Limited by hand-maintained `C_SIGS` (~400 lines), `layouts.py` (~270 lines) + `_rt/layout.cc` (~800 lines), flat
     offset-only `CStruct` views (returning `Any` under mypy/PyCharm), and no AOT / globals / TLS / RAII / C-extension
     emission.
2. **`paal/_rt/`** (~12k LOC of C++ compiled by host `clang++`/`g++` into `_rt.cpython-*.so`):
   - Mostly C11-level systems code + tiny RAII guards (`ActiveCodeGuard`, `FramelessGuard`), thread-local pointers,
     atomics, lock-free tables, and lots of repetitive CPython C-API boilerplate (`PyArg_ParseTuple`, `PyLong_As*` +
     `PyErr_Occurred()`, `PyMethodDef`, `PyType_Spec`, `RT_METHOD` / `RT_HELPER` constructors).
3. **`paal/tools/c/`** (pure-Python C11+GNU frontend, typed SSA `paal.tools.c.ir` + passes, `paal.qbe` + `paal.asm` backend, pure-Python
   ELF64 & Mach-O linkers):
   - Already compiles & links full CPython 3.15.3 / 3.15.3t (and free-threaded `.so` extensions) on `amd64-linux` and
     `arm64-linux` with zero external compiler/linker.

**Key question:** Can one typed-Python systems language (`llpy2`) sitting directly on `paal.tools.c.types` + `paal.tools.c.ir` serve **all
three** roles cleanly?

```
                     Typed Python AST (`@ll.fn`, `@ll.struct`, `@cpy.pyfunc`, ...)
                                              │
  C Headers (<Python.h>, pycore_*.h, ...)     │
         │                                    ▼
         ▼  paal.tools.c.{preprocess,parsing,types}   x.llpy2.sema.SemaBuilder
  x.llpy2.cimport (exact ABI layouts,  ───►  (monomorphization, type inference,
   #defines, enums, extern prototypes)        spec= pruning, RAII, type[T] args)
                                              │
                                              ▼
                                      x.llpy2.sema.OwnershipChecker
                                      (affine moves, lexical regions, NLL borrows)
                                              │
                                              ▼
                                      x.llpy2.sema.SModule (typed semantic IR)
                             ┌────────────────┼────────────────┐
                             ▼                ▼                ▼
                  AOT / _rt / Standalone    JIT Fast-Path    Pure-Python Mini-Miri
                  backends.cir.CirEmitter   backends.mir     backends.sim.Llpy2Simulator
                    -> paal.tools.c.ir      .MirEmitter      (byte-exact ABI + UAF/
                    -> paal.qbe/asm         (+ MirIntrinsic   double-free/OOB/scope
                    -> Elf/MachoLinker        Hook & exact=)  memory safety checks)
                    -> exe / .so / .o       -> paal.mir
```

---

## 2. Core Design Axes & Trade-Offs (For Brainstorming)

### Axis A: How to Define Structs (Mypy / PyCharm / Intellisense First!)

`paal/llpy`'s `CStruct` uses `Field(offset, u64)` descriptors whose `TYPE_CHECKING` stubs return `Any` — so neither
mypy nor PyCharm checks field types or catches typos on pointer dereferences.

**Proposed model in `x.llpy2`:**
- Native structs are normal annotated classes decorated with `@ll.struct(...)`:
  ```python
  @ll.struct(align=64)
  class ThreadCodeState:
      tstate: Ptr[PyThreadState]
      slots: Ptr[Ptr[void]]
      depth: Atomic[u64]
      cap: u64
      fl_state: Atomic[u64]
      inline_slots: Array[Ptr[void], 256]

      @ll.method
      def push(self: Ptr[ThreadCodeState], entry: Ptr[void]) -> u64:
          d: u64 = atomic_load(addr_of(self.depth), relaxed)
          ...
          return d
  ```
- **Why this is great for IDEs & mypy:**
  - `self.depth`, `p.slots[i]`, `s.tstate` all carry real static types!
  - Under `TYPE_CHECKING`, `Ptr[T]` can either be a generic wrapper whose `__getitem__(self, idx: int) -> T` and
    (via `@dataclass_transform` / protocol / `.val` or transparent `T` alias) preserve field types — wait: **this is a
    super interesting Python typing puzzle!**
    - Option 1 (`Ptr[T]` as a real generic class with `p[0].field` or `p.deref.field`): 100% mypy/PyCharm-sound for
      arbitrary `T` (`Ptr[i64]`, `Ptr[Node]`, `Ptr[Ptr[void]]`), because `Ptr[Node].deref` / `Ptr[Node][i]` has type
      `Node`! Slightly more verbose than C's `->` (`p[0].x` vs `p.x`), OR we allow **both** `p.x` (auto-deref in
      `llpy2`, matching `llpy` ergonomics!) AND `p[i].x` / `p.deref.x` (strict mypy-checked)!
    - Option 2 (`Ref[T]` = `T` under `TYPE_CHECKING`, `Ptr[T]` = explicit pointer): in method signatures or struct views,
      `tcs: Ref[ThreadCodeState]` lets mypy typecheck `tcs.depth` directly with zero `.deref` noise, while `Ptr[T]`
      models nullable/indexable raw pointers (`p + i`, `p[i]`, `p == NULL`).
    - **Let's discuss Option 1 vs Option 2!** Having BOTH `Ptr[T]` (nullable, indexable, pointer arithmetic) and
      `Ref[T]` (non-null single-object pointer that aliases `T` under `TYPE_CHECKING` so `ref.field` is 100%
      mypy+PyCharm checked!) feels *extremely* sweet — especially for `self: Ref[MyStruct]` and CPython `PyList` views!
  - **Live-validated Python 3.15 + mypy ergonomics (proven in `x/llpy2/backends/tests/test_backends.py`):**
    - `@ta.dataclass_transform()` on `@ll.struct` makes mypy/PyCharm synthesize typed `__init__` constructors automatically.
    - `Array[T, ta.Literal[N]]` (and `Array[T, N]` at runtime) passes strict mypy with zero `# type: ignore`.
    - `void: ta.TypeAlias = None` lets `-> void` pass mypy cleanly without missing-return complaints.
    - Python 3.15 PEP 649 deferred annotations mean `def bump(self: Ref[CounterBox], ...)` needs **no quotes** around self-types!
    - `def __exit__(self: Ref[Guard], *exc: object) -> void:` + Python `global` declarations make RAII guards and TLS/global writes 100% clean under `ruff`, `flake8`, AND `mypy`!

### Axis B: Reading Real C Headers vs Hand-Maintained Layouts

We literally just built a pure-Python C11+GNU preprocessor + parser + LP64 layout engine that parses all of CPython
3.15.3's headers! Look what `x.llpy2.cimport` unlocks:

- **Zero hand-maintained `offsetof` tables (`_rt/layout.cc` + `llpy/layouts.py`)!**
  `cimport` parses `<Python.h>` + `<internal/pycore_object.h>` + `<internal/pycore_dict.h>` directly for the target
  `TargetSpec` (host OR cross-target!) and yields exact `RecordLayout` (`sizeof`, `alignof`, every field's byte offset
  and `CType`), `enum` constants, integer `#define` macros, and `extern` C function prototypes.
- **How does mypy/PyCharm see C-imported structs and functions?**
  - **Build-time / on-demand `.pyi` stub generation (`cimport.emit_pyi(...)`):** just like `mypy` stubs or `bindgen`,
    we can emit a checked-in or generated `_cdefs_cpython.pyi` (or `_cdefs_cpython.py` with typed `@ll.extern_struct`
    views) directly from the headers — zero hand-written drift, full IDE autocomplete on `PyListObject.ob_item`,
    `PyLong_FromLongLong(v: i64) -> PyObj`, etc.!
  - **Live runtime mode (for `llpy` / JIT):** in the live process, `cimport` can either parse headers once (cached by
    header mtime/hash) OR bind to a pre-generated static layout snapshot so user-process startup stays instant
    (respecting `paal`'s `lite` / lazy-compiler startup budget!).

### Axis C: Sharing `paal.tools.c.ir` vs Having a Separate IR

**Verdict from prototyping: sharing `paal.tools.c.ir` directly is a MASSIVE win, with only 3 small JIT-facing additions needed:**

What `paal.tools.c.ir` **already gives `llpy2` for free:**
- Typed SSA instructions (`Alloca`, `Load`, `Store`, `Blit`, `ZeroMem`, `BinOp`, `UnaryOp`, `CmpOp`, `Cast`, `PtrAdd`,
  `Copy`, `Call`, `Phi`, `Switch`, `Branch`, `Jump`, `Return`, `DynAlloca`, `VaStart`/`VaArg`, `DbgLoc`).
- Full 1/2/4/8B C11 atomics (`AtomicLoad`, `AtomicStore`, `AtomicRmw`, `AtomicCas`, `AtomicFence`) across amd64 & arm64.
- Globals, `.rodata`, `.init_array`/`.fini_array` with priorities, `_Thread_local` (`PT_TLS` / Darwin TLV), weak symbols.
- `IrVerifier` + full optimization pipeline (`InlinePass`, `ConstantFoldingPass`, `SimplifyCfgPass`, `DeadCodeElimPass`,
  `DeadGlobalStripPass`).
- Full AOT backend (`QbeCodeGenerator` -> `paal.qbe` -> `paal.asm`) + pure-Python linkers (`ElfLinker`, `MachoLinker`).

What `paal/llpy` (JIT-inlining into HIR/MIR) needs on top of `paal.tools.c.ir`:
1. **Hot/cold block hints (`IrBlock.cold: bool = False`)**: tiny optional field on `IrBlock`; AOT can ignore or forward
   to QBE cold placement, MIR emitter sets `b.block(lbl, cold=blk.cold)`!
2. **Scalar vs Address constant distinction (for Vault relocation)**: `IntConst.is_addr: bool = False` (or `ScalarConst`
   preservation in MIR emitter) so Vault knows which 64-bit constants are process addresses vs pure integer literals.
3. **CPython MIR Macro intrinsics (`Incref`, `Decref`, `SrNew`, `SrClose`, `SrBorrow`, `SrDup`, `SrTryNewCompare`, ...)**:
   Represented in `paal.tools.c.ir` as calls to reserved `@__llpy_cpy_*` intrinsics (or a dedicated `IrIntrinsic` op):
   - **MIR JIT backend (`IrToMirEmitter`)** translates them 1-to-1 into `paal.cpy.ops.*` MIR `Macro` nodes so HIR/MIR
     optimizations and `cpy.pipeline.legalize` work identically to `paal/llpy` today!
   - **AOT `_rt` backend** expands them directly into inline biased-refcount IR (or CPython C-API calls)!

### Axis D: Replacing `paal/_rt`'s C++ with `llpy2` — What Actually Needs Language Support?

Auditing all 17 `.cc` files in `paal/_rt/`:
- **Already trivial in `llpy2` on `paal.tools.c.ir`:**
  - `layout.cc` (~800 LOC): **entirely eliminated** by `cimport`!
  - `words.cc` (RawWords + atomic read/write helpers), `virtpool.cc`, `codememory.cc` (`mmap`/`mprotect`/bump arena),
    `reclaim.cc` (`ThreadCodeState` + `ActiveCodeGuard` + `FramelessGuard` + QSBR sweep), `helpers.cc`, `eval.cc`,
    `calls.cc`, `hir_frames.cc`, `deopt_vm.cc`, `codestate.cc`, `plans.cc`, `watches.cc`, `noted_types.cc`, `structs.cc`.
- **Features from C++ that `_rt` actually uses (surprisingly few!):**
  1. **Zero-cost RAII scope guards** (`ActiveCodeGuard`, `FramelessGuard`, `PyMutex` lock guards, `Py_DECREF` guards):
     - In Python syntax, **`with guard:`** is *born* for this!
     - Lower `with LockGuard(addr_of(lock)) as g:` directly to stack-allocated `g`, inline `__enter__`, and emit
       `__exit__` on EVERY scope exit (fallthrough, `return`, `break`, `continue`) using the exact same cleanup-scope
       unwinding mechanism we just built for `__attribute__((cleanup))` in `paal.tools.c`! Zero heap allocation, zero exceptions!
  2. **Simple generic containers** (`Vec[T]`, `HashMap[K, V]` — replacing `std::vector` / `std::unordered_map`):
     - Can be written ONCE in pure `llpy2` with compile-time monomorphization (`@ll.generic` / type-parameter
       specialization, just like `spec=` specialization!). No STL, no exceptions, no RTTI, zero C++ runtime dependency!
  3. **Intrusive registration (`RT_METHOD`, `RT_HELPER`)**:
     - Even *better* than C++ static constructors (`MethodReg`): because `llpy2` is a Python metaprogramming compiler,
       `@ll.pyfunc` / `@ll.rt_helper` simply collect definitions at compile time and emit ONE flat, sorted, read-only
       `PyMethodDef[]` / helper address table directly into `.rodata` — **zero runtime startup constructors needed**
       (while still supporting `@ll.fn(constructor=True, priority=...)` whenever real init hooks are wanted!).
  4. **Atomic operations & thread-locals**:
     - First-class `Atomic[T]` + `atomic_load/store/fetch_add/xchg/cas/fence` and `ThreadLocal[T]` — already native in
       `paal.tools.c.ir` + `paal.qbe`!
  5. **CPython C-extension glue (`@ll.pyfunc`, `@ll.pyclass`, `@ll.pymodule`)**:
     - Eliminates 80% of `_rt`'s boilerplate (`PyArg_ParseTuple`, `PyLong_As*` + `PyErr_Occurred()`, `PyType_Spec`,
       `PyModuleDef`, `Py_MOD_GIL_NOT_USED` slot)!
     - Auto-generated wrappers live directly in `paal.tools.c.ir` (no C codegen!) and call the same underlying native `@ll.fn`!

### Axis E: CPython Interop Glue (`@ll.pyfunc` / `@ll.pyclass`) — How Far Should It Go?

Worth brainstorming carefully:
- **Level 1 (implemented in this prototype):** `@ll.pyfunc` auto-generates `METH_FASTCALL` wrappers for primitive/pointer
  arguments (`i64`, `u64`, `i32`, `u32`, `f64`, `bool_`, `PyObj`, `void` -> `Py_None`) + `PyMethodDef[]` + PEP 489
  `PyModuleDef` with `Py_MOD_GIL_NOT_USED` + `PyInit_<mod>`.
- **Level 2 (for `_rt`):** `@ll.pyclass` (like `RawWords`, `CodeMemory` in `_rt`) auto-generating `PyObject_HEAD`
  prefix, `tp_new`, `tp_dealloc`, `PyGetSetDef` properties, `PyMethodDef` methods, and `PyTypeObject` / `PyType_Spec`!
- **Level 3 (optional mypyc-ish ergonomics):** default arguments, keyword arguments (`METH_FASTCALL | METH_KEYWORDS`),
  `Result[T]` / `PyErr` propagation (`try_py(...)` / `?`-like early `NULL` return with automatic `Py_DECREF` of owned
  `PyRef` locals via RAII cleanup!). Think about an **owned `PyRef` RAII type** that automatically calls `Py_DECREF` on
  every early error return unless moved (`steal(ref)`) — that alone eliminates the #1 source of refcount bugs in `_rt`!

---

## 3. Open Questions to Brainstorm Together

1. **Pointer ergonomics vs mypy strictness:** Do you prefer `Ref[T]` (aliases `T` under `TYPE_CHECKING` so `obj.field` is
   100% mypy-checked without `.deref`) + `Ptr[T]` (raw nullable/indexable pointer), or `Ptr[T]` only with `.deref` /
   auto-deref?
2. **Where does `paal.tools.c.ir` live long-term?** If both `paal.tools.c` and `x.llpy2` emit the exact same IR, does `paal.tools.c.ir` eventually
   get lifted into a shared `paal/cir` (or `x/ir`), or stay inside `paal.tools.c.ir` for now?
3. **One IR vs two IRs for JIT:** Should `llpy2` emit `paal.tools.c.ir` -> `IrToMirEmitter` -> `paal.mir` (unifying everything,
   one lowerer to maintain), OR emit `paal.mir` directly for `@mir_inline` hot paths (zero translation overhead during
   JIT compilation)? (We can benchmark `IrToMirEmitter` overhead — for small inline helpers it's microseconds, and
   specializing directly on `paal.tools.c.ir` can even cache the unspecialized IR!)
4. **C header parsing vs checked-in layout snapshots:** For `paal` user-process startup speed, should `cimport` be an
   AOT/build-time step (generating a `.py` / `.json` ABI snapshot + `.pyi` stub), or also run lazily in compiler worker
   subprocesses?
5. **Generics / monomorphization:** Should `llpy2` support compile-time generic structs/functions (e.g. `Vec[T]`,
   `HashMap[K, V]` via `Generic[T]` + type-argument monomorphization) to replace `_rt`'s `std::vector` /
   `std::unordered_map`, or keep `_rt` containers manually typed / macro-generated?
6. **Owned `PyRef` / RAII refcounting:** Want a built-in `PyRef` linear/RAII type that auto-`Py_DECREF`s on scope exit
   unless stolen (`move(r)`), or explicit `with DecrefGuard(obj):`?
7. **Dual-mode execution (testing):** Should pure computational `@ll.fn`s optionally also remain runnable as plain
   Python for quick unit debugging, or stay AST-only (never executed as Python, like `llpy`)?

---

## 4. Round-2 Experimental Findings (Measured & Validated)

1. **Strict layering (`x/llpy2` core vs `x/llpy2/cpy`):**
   - Core `x/llpy2` is now 100% CPython-agnostic (zero `PyObj`, `pyfunc`, `pyclass`, or glue references).
   - `x/llpy2/cpy` sits strictly on top: `@cpy.pyclass` simply composes core `@ll.struct(prefix_fields=('ob_base', 'PyObject'))`, and `PyRef` (owned RAII `PyObject *` that auto-`Py_DecRef`s on error unless `.steal()`ed) is itself a 12-line pure-`llpy2` `@struct` with `__enter__`/`__exit__` — zero core compiler magic!
2. **Direct AST -> `paal.mir` fast-path (`x/llpy2/mir_fast.py`):**
   - Shares the exact same `x.llpy2` types, `CHeaderModule` layouts, `spec=`, `with` RAII, and `Ref`/`Ptr` semantics, plus adds `likely()`/`unlikely()` -> `b.mark_cold(...)` and `ScalarConst` vs address `Const`.
   - Warm compile benchmark (`mir_fib`): **~303 us/fn** direct vs **~1095 us/fn** via `paal.tools.c.ir -> passes -> IrToMirEmitter` (**~3.6x faster**), with identical native `CodeMemory` execution.
3. **Build-time JSON ABI snapshots + live `cimport` (`x/llpy2/cimport.py`):**
   - `CHeaderModule.to_json(structs=..., functions=..., constants=...)` computes the compact transitive closure of referenced C records.
   - Full CPython 3.15t glue ABI (`PyObject`, `PyTypeObject`, `PyType_Spec`, `PyType_Slot`, `PyGetSetDef`, `PyMethodDef`, `PyModuleDef`, `PyModuleDef_Slot`, macros, functions) compacts to **~42.6 KB JSON** and reloads via `CHeaderModule.from_json(...)` in **~2.9 ms** vs **~2535 ms** live `<Python.h>` preprocess+parse (**~862x faster**), with zero C preprocessing during extension builds.
4. **Runtime dual-mode execution IS genuinely doable (`x/llpy2/sim.py`):**
   - `Llpy2Simulator` executes the exact same `@ll.fn`/`@ll.struct` ASTs directly in pure Python backed by `bytearray` memory regions laid out with `paal.tools.c.types.LayoutCalculator`!
   - Gives bit-for-bit C ABI layout (`sizeof`/`alignof`/`offsetof`, byte-level pointer type punning `cast(Ptr[u8], addr_of(s))`, fixed-width integer wrapping, C truncation-toward-zero division), `addr_of` on locals/fields/globals/TLS, `threading.local()` TLS, lock-synchronized atomics, full `with` RAII unwinding, pluggable `externs={...}` hooks, AND Miri-style safety traps (NULL deref, intra-struct `Array[T, N]` OOB, and use-after-scope dangling stack pointers!).
   - **Honest boundary:** pure-Python simulation stops at external native C calls unless mocked/bridged via `externs={...}`, and executes via an AST evaluator (ideal for unit testing, debugging, and 4-way differential testing `sim == mir_fast == ir_to_mir == aot_elf`, not for production speed).
5. **`paal/_rt` conversion experiment (`RawWords` + `MiniThreadCodeState` + `MiniActiveCodeGuard` + `PyRef`):**
   - Ported `RawWords` (`paal/_rt/words.cc`: `calloc`/`free`, `ValueError`/`IndexError`, `addr`/`nwords` properties, relaxed-atomic `read_u64`/`write_u64`), `atomic_read_u64`/`atomic_write_u64`, `MiniThreadCodeState` + `MiniActiveCodeGuard` (`paal/_rt/reclaim.hh`), and `PyRef` RAII into a live free-threaded CPython 3.15.3t `.so` built from the JSON ABI snapshot (zero C codegen!).
   - **Shared-library TLS resolved in Round 3:** passing `pic=True` to `QbeCodeGenerator.generate` in `PyExtensionCompiler.build_extension` immediately activates `paal.tools.c`'s Initial-Exec TLS (`R_X86_64_GOTTPOFF` + `DF_STATIC_TLS`), giving real per-thread `thread_local` inside `dlopen()`-ed free-threaded CPython 3.15.3t `.so` extensions across concurrent threads!

---

## 5. Round-3 (Path A) Unified Frontend, Generics, Ownership/Regions & Three Proving Grounds

1. **Unified typed semantic IR (`x/llpy2/sema/`):**
   - Replaced the three duplicated raw-AST walkers (`lowering.py`, `mir_fast.py`, `sim.py`) with a single `SemaBuilder` -> monomorphized `SModule` -> `OwnershipChecker` pipeline feeding four thin backends in `x/llpy2/backends/` (`CirEmitter`, `MirEmitter`, `IrToMirEmitter`, `Llpy2Simulator`).
   - Added compile-time generics & monomorphization supporting both Python 3.15 PEP 695 (`class Vec[T]:`, `def swap[T](...):`) and classic `ta.TypeVar`/`ta.Generic`, callsite type-argument inference, explicit specialization (`clamp_val[i64](...)`), generic static methods (`Vec[T].new()`, `HashMap[K, V].new(...)`), and compile-time `ty: type[T]` parameters (`arena.alloc(Point)` -> zero runtime `type` argument!).
2. **Zero-annotation Ownership, Regions & NLL Borrow Checking (`x/llpy2/sema/check/`):**
   - **Affine ownership (`@struct(affine=True)`, `@consume`, `move()`, `drop()`):** catches double-consume (`PyRef.steal()`), use-after-move, conditional move, unconsumed resource leaks, overwriting live affine vars, and moving outer affine vars across loop iterations.
   - **Lexical regions (`@struct(region=True)`, `@struct(borrow=True)`, `@borrows('self')`):** tracks scope depth and pointer/borrow provenance through `addr_of`, `cast`, struct fields, and method returns — statically rejecting returning or escaping `Ref`/`MutRef`/`Slice`/`Arena` pointers past their owner's scope, while allowing multiple coexisting allocations inside a monotonic `Arena`.
   - **NLL borrow exclusivity:** backward liveness analysis ends borrows at their last use, rejecting container mutation (`Vec.push`) or `drop()` while a derived `Slice` is still live (including loop-carried uses), while allowing mutation immediately after the slice's last use.
3. **Zero-GC generic standard library (`x/llpy2/std/`):**
   - `Slice[T]` (`@struct(borrow=True)`), `Vec[T]` (`@struct(affine=True)`), `HashMap[K, V]` (`@struct(affine=True)`, explicit `u8` state tags supporting sentinel-edge keys `0` and `-1`), and `Arena` (`@struct(affine=True, region=True)` with typed `alloc(T)` and `alloc_slice(T, n)`).
   - Pure-Python `Llpy2Simulator` extended with Mini-Miri heap tracking (`malloc`/`calloc`/`realloc`/`free`/`memcpy`/`memset`) catching UAF, double-free, invalid-free, OOB, NULL, and use-after-scope dynamically.
4. **Measured across all three Path A proving grounds (`x/llpy2/tests/`):**
   - **Standalone Go-like native ELF64 binary (zero CPython):** `Arena` + `Vec[i64]` + `HashMap[u64, i64]` + `Slice[i64]` + generics + `match` + atomics links to **5,936 bytes (5.8 KB)** and matches `Llpy2Simulator` bit-for-bit.
   - **`paal/llpy` JIT parity:** `CpyMirIntrinsicHook` in `x/llpy2/cpy/mirintrinsics.py` emits `paal.cpy.ops.*` MIR macros (`Incref`, `Decref`, `SrNew`, `SrClose`, `SrBorrow`, `SrAsObjBorrow`, `SrDup`, `SrTryNewCompare`) + `exact=` `ob_type` constant folding -> `paal.cpy.pipeline.legalize` -> `CodeMemory` with exact refcounts, while keeping core `x/llpy2` 100% CPython-free. Warm `mir_fib` compile latency: **~326 us/fn** (`build_sema`) + **~184 us/fn** (cached `SModule` -> `MirEmitter`), **~600 us/fn** uncached vs **~847 us/fn** via `CirEmitter -> passes -> IrToMirEmitter` (~1.41x uncached, ~4.6x with cached `SModule`).
   - **Free-threaded CPython 3.15.3t `.so` extension:** combines generic `Vec`/`HashMap`/`Arena`, affine `PyRef`, AND real per-thread Initial-Exec `thread_local` (`GOTTPOFF` + `DF_STATIC_TLS` via `pic=True`) across 4 concurrent threads with GIL disabled.

---

## 6. Architectural & Code Style Principles (Guice-Style Decomposition)

All of `x/llpy2` follows `CODESTYLE.md`'s hexagonal, constructor-DI-ready design with downward-only acyclic
collaborator DAGs:

- **Decomposed subpackages:**
  - `x/llpy2/cimport/` (`fingerprint`, `importer`, `module`, `snapshot`, `__main__`)
  - `x/llpy2/sema/` (`astcache`, `modcache`, `enums`, `generics`, `nodes`, `types`) + `sema/build/` (`builder`,
    `calls`, `exprs`, `intrinsics`, `patch`, `registry`, `stmts`, `typeann`) + `sema/check/` (`checker`, `exprs`,
    `liveness`, `rules`, `state`)
  - `x/llpy2/backends/cir/` (`emitter`, `exprs`, `state`), `backends/mir/` (`emitter`, `exprs`, `hooks`, `preserve`,
    `state`, `types`), `backends/sim/` (`simulator`, `eval`, `memory`)
  - `x/llpy2/cpy/glue/` (`abi`, `boxing`, `builder`, `compiler`, `kwargs`, `pyclass`, `slots`, `tu`),
    `x/llpy2/cpy/jit/` (`adapter`, `cstrpool`, `exact`, `stubreg`), `cpy/__main__.py`, and
    `x/llpy2/cpy/middle/` (`capi`, `compiler`, `exprs`, `lowering`, `refscope`, `spec`, `types`)
  - Tests colocated nearest to the code they exercise: `sema/tests/`, `backends/tests/`, `std/tests/`, `cpy/tests/`,
    `cpy/middle/tests/`, and cross-cutting integration/hygiene tests in `x/llpy2/tests/`.
- **Explicit constructor injection, zero god objects:** Collaborators (including `AstSourceCache`) are passed as
  explicit keyword-only constructor kwargs (with sensible defaults or `| None = None`). Never thread a single giant
  `Context`/`Config` bag through every layer, and never reach through one dependency to grab another (no transitive
  dependencies).
- **Zero mutable global state:** Enforced by `x/llpy2/tests/test_hygiene.py` (AST check guaranteeing zero module-level
  mutable `dict`/`list`/`set` globals, zero `cpy` imports in core `x/llpy2`, zero underscore non-test module names,
  and explicit `AstSourceCache` isolation).
- **Readable spacing:** Always separate logical paragraphs and symmetric `if`/`elif` branches with blank lines.

---

## 7. Round-4 Design: Tagged Unions + Go-Like Stdlib & Middle-Language Layer

### Track A: Tagged Unions (`@enum`), Exhaustive `match` & Go-Like Native Stdlib

- **Syntax & static typing (`x/llpy2/enums.py` + `x/llpy2/sema/enums.py`):**
  ```python
  @enum
  class Result[T, E]:
      OK: Variant[T]
      ERR: Variant[E]
  ```
  - Unit variants declare `NONE: UnitVariant` (or `Variant[void]`) and data variants declare `SOME: Variant[T]`.
  - **Automatic ownership & region propagation:** An instantiated `@enum` is automatically `affine=True` if *any*
    variant payload is affine (e.g. `Result[File, i32]`, `Option[Vec[u64]]`), and automatically `is_borrow=True` if
    *any* payload is a borrow (`Option[Slice[u64]]`).
- **C-ABI layout:** Lowered via `LayoutCalculator` to `struct { u32 _tag; union { payload_0; ... } _payload; }` (or
  compact `u32 _tag` when all variants are unit variants). Identical layout across `CirEmitter`, `MirEmitter`, and
  `Llpy2Simulator`.
- **Exhaustive `match`:** `match res: case Result.OK(val): ... case Result.ERR(err): ...` checks completeness,
  rejects duplicate or unknown variants and arity mismatches at compile time, and supports affine move-extraction
  (`match move(res):`) in `OwnershipChecker`.
- **Go-like native stdlib (`x/llpy2/std/`):**
  - `Option[T]` (`option.py`), `Result[T, E]` (`result.py`),
  - `Str` (borrowed UTF-8 view) & `StrBuf` (owned affine UTF-8 builder with NLL-checked `as_str()` and null-terminated
    `as_cstr()`) (`str.py`),
  - `File` (affine POSIX fd wrapper returning `Result[File, i32]` / `Result[i64, i32]` with RAII `close`) (`io.py`),
  - `SpinMutex` + affine `SpinGuard` and `OsThread` (`pthread_create` / `pthread_join`) (`sync.py`).

### Track B: Middle-Language Layer (`x/llpy2/cpy/middle/`)

A strictly layered Cython/mypyc-style compiler sitting entirely inside `x/llpy2/cpy/middle/` (zero imports or awareness
in core `x/llpy2`) that compiles hybrid static + dynamic Python functions (`@middle`) to native free-threaded `.so`
extensions via `PyExtensionCompiler`:

```
  @middle def fn(xs: list, scale: i64, box: PointObj) -> object:
          │
          ▼  x.llpy2.cpy.middle.lowering.MiddleAstLowerer
             (injected: MiddleTypeResolver, CapiCatalog, MiddleConfig)
             + OwnedRefScopeTracker (lexical PyRef cleanup + safe-swap + exception unwind)
          │
          ▼  Explicit, RAII-safe x.llpy2 AST + FnSpec
          │  (auto boxing/unboxing, list/dict/@pyclass fast paths, PyErr propagation)
          ▼
  PyExtensionCompiler -> SemaBuilder -> OwnershipChecker -> CirEmitter -> paal.qbe/asm -> .so
```

- **Automatic `PyRef` lifetime & zero-leak exception unwinding:** Every owned `object` local and intermediate temporary
  is tracked in lexical cleanup scopes. On any C-API `NULL` return or `raise ValueError(...)`, every live owned
  reference is deterministically `Py_DecRef`'d before returning `NULL`; reassignments (`acc = acc + prod`) compute the
  new value first, check errors, `Py_DecRef` the old slot, and store the new reference.
- **Static/dynamic boundary & fast paths:**
  - Unboxed native `i64`/`f64`/`bool_` loops stay 100% native QBE code with automatic boxing/unboxing at dynamic edges.
  - `list`-typed args emit `PyList_CheckExact` + direct `ob_size` / `ob_item[i]` fast paths with generic fallback.
  - `dict`-typed args emit `PyDict_GetItemWithError` / `PyDict_SetItem` / `PyDict_Contains` fast paths.
  - `@pyclass`-typed args emit `ob_type == <heap type>` guards + direct native C-struct field reads/writes with zero
    `PyObject_GetAttrString` overhead.
