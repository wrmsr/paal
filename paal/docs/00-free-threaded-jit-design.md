# A Mostly-Python PEP 523 JIT for Free-Threaded CPython 3.14

Status: design brief / architectural charter  
Primary target: CPython 3.14 free-threaded build, macOS Apple Silicon / arm64  
Pinned runtime: exactly CPython 3.14.10, free-threaded (`3.14.10t`) - one patch release at a time, bumped deliberately;
the GIL build is permanently out of scope  
Immediate secondary target: Linux arm64  
Later target: Linux amd64  
Non-goal: supporting CPython < 3.14  
Non-goal: using CPython's built-in copy-and-patch experimental JIT

## 1. Executive summary

This project is an experimental method-level JIT for **unmodified CPython functions**, installed through CPython's frame-evaluation hook in the style enabled by **PEP 523**. The goal is not merely to allocate native code and call it from Python. The goal is to replace the normal evaluation of ordinary CPython code objects: a normal function such as

```python
def f(a, b):
    return a + b
```

should initially execute through the normal interpreter, become observed/profied/hot, be compiled in the background, and then have future calls enter generated native arm64 code from the PEP 523 eval-frame hook.

The project deliberately keeps as much logic as possible in Python:

- bytecode modeling
- bytecode filtering
- code object analysis
- control-flow and stack analysis
- IR design
- register-allocation experiments
- arm64 assembly emission
- relocation/literal-pool handling
- helper-call lowering
- profiling policy
- compilation queue policy
- debug logging
- disassembly/dumps
- invalidation metadata

C is used where it is the right tool:

- installing and restoring the CPython eval-frame hook
- touching CPython private structs
- reading `_PyInterpreterFrame` and `PyCodeObject` internals
- exposing stable project-level views of those internals to Python
- executable-memory allocation/protection/cache invalidation
- native-entry trampolines
- runtime helper functions
- atomic JIT state transitions
- safe interaction with CPython free-threaded runtime invariants

This split is central to the project. The C layer is not intended to become the compiler. The C layer is a narrow runtime kernel. The compiler brain lives in Python.

The design is intentionally biased toward **free-threaded CPython** from day one. Without free-threading, a Python compiler thread doing analysis/codegen while holding or fighting over the GIL would be a non-starter for real application latency. With free-threaded Python, a single background JIT thread can perform profiling analysis and compilation while application threads continue to make progress. The emitted code itself must also be safe in a no-GIL CPython process from the beginning.

## 2. Current external context

### 2.1 CPython 3.14 free-threading

Python 3.14 makes the free-threaded build officially supported, though still optional. The Python 3.14 documentation describes this as the beginning of the phase in which free-threaded Python is supported but not yet the default. The same Python 3.14 documentation states that the official macOS and Windows binaries include CPython's experimental JIT, but that **free-threaded builds do not support that built-in JIT**.

This project is not targeting CPython's built-in JIT. The built-in JIT's lack of free-threaded support is still relevant because it means this project is operating in a relatively underexplored combination: free-threaded CPython plus external eval-frame native-code execution.

PEP 703 is the underlying free-threading proposal. It introduced the `--disable-gil` build mode and describes the need for significant CPython internals changes to make execution thread-safe without the GIL, while preserving relatively few public API changes. In a free-threaded CPython process, JITted code must not assume the historical global interpreter lock protects object internals.

Practical consequence: generated code must not directly mutate CPython object internals, container internals, type dicts, or refcount fields. Initial code should go through CPython C API functions or project-owned runtime helpers. This may be slow. That is acceptable.

### 2.2 PEP 523

PEP 523 added a frame-evaluation extension point: CPython can call a per-interpreter function pointer to evaluate Python frames. The PEP explicitly motivates this as a mechanism that allows external C code to control frame evaluation and enables method-level JITs without CPython itself directly providing that JIT.

The practical caveat is that the relevant modern hooks are not a polished, stable, public pluggable-JIT ABI. In practice, an external JIT that wants to participate at this level should expect to use CPython private/unstable APIs and headers, especially for `_PyInterpreterFrame`, `_PyEval_EvalFrameDefault`, and interpreter-state frame-eval configuration.

That is acceptable here. This project is explicitly CPython-3.14-only. It is allowed to use internal headers and to be rebuilt with/against a particular CPython build.

### 2.3 CinderX

CinderX is useful as a proof point. CinderX is a Python extension from Meta that includes a JIT compiler for Python bytecode to native machine code. Its README currently states that Python 3.14 is the first stock CPython version CinderX supports; older supported versions historically depended on Meta's forked CPython runtime. It also lists macOS/aarch64 and Linux/aarch64 as supported platform combinations.

This project is not attempting to copy CinderX. CinderX is production-performance-driven and contains substantial C/C++ implementation. This project is introspection/debuggability/iteration-driven and deliberately pushes compiler logic into Python. But CinderX validates the general idea that stock CPython 3.14 can host a serious external JIT extension.

### 2.4 `ctypes.pythonapi`

`ctypes.pythonapi` can locate CPython C API exports in the current process. It can be used to obtain addresses for symbols such as `Py_IncRef`, `Py_DecRef`, `PyDict_Size`, or `PyNumber_Add`.

This is excellent for exploration and tests:

```python
import ctypes

addr = ctypes.cast(ctypes.pythonapi.Py_IncRef, ctypes.c_void_p).value
```

However, generated code should not depend on `ctypes` as the authoritative runtime ABI. A real generated-code ABI should come from the C runtime extension as a helper table. Reasons:

1. Many helpers will be project-specific wrappers, not raw CPython exports.
2. The generated-code ABI should be deliberately stable for this project even when CPython internals move.
3. Some CPython C API functions have inconvenient signatures for generated code.
4. `ctypes` call semantics are irrelevant to generated native code. When JITted code branches to an address, it is making a native call, not a ctypes call.
5. Centralizing helper addresses in C gives one place to adapt free-threaded CPython refcounting, error handling, thread-state handling, and private-frame access.

The rule is:

> `ctypes.pythonapi` is fine for prototyping and sanity checks. `paal._rt.get_helper_addrs()` should be the runtime source of truth.

## 3. Project philosophy

### 3.1 Python owns compiler policy

The point of the project is not to prove that Python can emit bytes. It is to make compiler development feel like Python development:

- easy iteration
- easy logging
- easy object inspection
- easy unit tests
- easy IR dumps
- easy experimentation with different lowering approaches
- no compile/link cycle for every compiler-policy edit
- integration with normal Python debugging tools where possible

This is similar in spirit to the reason compiler projects like Graal are attractive: writing large compiler systems in a high-level language is more pleasant than writing everything in C or C++.

The project accepts that this makes compilation slower. That is fine. Compilation happens in a background JIT thread. The long-term win is not faster compilation. The long-term win is a better development loop and a more hackable compiler.

### 3.2 C owns CPython surgery

C should be used where Python would create fragility or undefined behavior:

- evaluating frames
- reading/writing `_PyInterpreterFrame`
- dealing with `PyThreadState`
- respecting CPython private struct layout
- executable-memory lifecycle
- instruction-cache invalidation
- arm64 ABI boundary code
- per-code native-entry state
- atomic state transitions
- refcount/error cleanup helpers

C should expose deliberately small and boring APIs to Python. Python should not encode CPython struct offsets as constants. Python should receive stable project-level abstractions such as `CodeInfo`, helper-address tables, code-memory objects, and attach/disable operations.

### 3.3 Correctness first, performance later

The first generated code can be very dumb:

```c
PyObject *a = local[0];
Py_IncRef(a);

PyObject *b = local[1];
Py_IncRef(b);

PyObject *r = jit_binary_add(tstate, a, b);

Py_DecRef(a);
Py_DecRef(b);

if (r == NULL) return NULL;
return r;
```

This is not fast. It may be slower than CPython for a long time. That is acceptable.

The first milestone is not speed. The first milestone is end-to-end replacement of an unmodified CPython function's execution through PEP 523:

```text
ordinary function call
  -> CPython frame creation
  -> PEP 523 eval-frame hook
  -> project-native code entry
  -> generated arm64 executes
  -> result returned as normal PyObject*
```

### 3.4 Free-threaded from day one

Generated code must be compatible with no-GIL CPython from day one.

Initial generated code should:

- call exported CPython/runtime helpers for refcounting
- never hand-edit object header fields
- never directly mutate dict/list/type internals
- never assume a global lock protects Python object state
- receive a valid `PyThreadState *`
- return `NULL` on exception exactly like C API code
- keep generated-code lifetime conservative, initially by never freeing code pages

The single JIT thread itself does not need to be parallel. It can process compilation requests serially. The important thing is that app threads are not blocked by compilation and that generated code can run safely in a free-threaded process.

### 3.5 No self-hosting assumptions

The idea that the JIT might eventually speed up its own Python compiler is amusing and perhaps aspirational, but it is not a design input for the initial system.

The JIT implementation packages should initially be blacklisted from JIT compilation:

```python
paal.exclude_module_prefix("paal")
```

Self-compilation should only be considered after the runtime, compiler, invalidation, and deoptimization stories are mature.

## 4. Goals and non-goals

### 4.1 Long-term goals

Long-term aspirational goals:

1. Method-level JIT for ordinary CPython code objects.
2. Free-threaded-first design.
3. One process can have a shared code cache and profiling state across many application threads.
4. Compilation runs in a background JIT thread and does not block application execution.
5. Generated code starts very conservative and gradually learns fast paths.
6. Python-side compiler is pleasant to inspect, modify, and debug.
7. Native code has good debug dumps, relocations, IR dumps, and tracing.
8. macOS Apple Silicon is the primary development target.
9. Linux arm64 follows shortly.
10. Linux amd64 follows later.
11. Eventually support enough Python to accelerate real workloads.

### 4.2 Initial goals

Initial end-to-end target:

```python
def f(a, b):
    return a + b
```

Requirements for the initial target:

- CPython 3.14 only.
- Free-threaded build only.
- PEP 523 hook is installed.
- The function is ordinary CPython code, not a custom wrapper call.
- The eval-frame hook detects/uses attached native code.
- Native arm64 code is generated by Python.
- Native arm64 code calls runtime helpers for refcounting and addition.
- The generated code behaves like conservative pseudo-C.
- Exceptions from `PyNumber_Add`-style helper calls propagate correctly.
- Unsupported functions simply run in the interpreter.
- The JIT compiler runs in a single background Python thread.
- Generated code memory is initially never freed.

### 4.3 Explicit non-goals

Non-goals for the first repo phase:

- performance wins
- tracing JIT
- full CPython bytecode support
- generators
- coroutines
- closures/cell vars
- exception tables
- `try`/`except`/`finally`
- `with`
- `yield`
- OSR
- real deoptimization
- inline caches
- direct object-layout fast paths
- direct refcount field updates
- compiled-code unloading
- multiple compiler threads
- CPython older than 3.14
- stable ABI / limited API compatibility
- Windows
- x86-64 macOS
- integrating with CPython's built-in experimental JIT

## 5. Runtime phases

The desired runtime behavior is staged:

```text
phase 0: normal Python speed
phase 1: tiny profiling/statistics overhead
phase 2: background analysis/compilation overhead on the single JIT thread
phase 3: atomic compiled-code installation
phase 4: future calls jump to native code
```

The application thread should never synchronously compile. The frame-eval hook can count calls and enqueue compilation, but it should then keep interpreting.

Application-thread behavior:

```text
enter frame
  if JIT disabled for thread: default eval
  if code state READY: call native entry
  if code state COUNTING: update counter, maybe enqueue compile, default eval
  if code state COMPILING: default eval
  if code state FAILED/DISABLED: default eval
```

JIT-thread behavior:

```text
wait for compile request
snapshot code info through C runtime
compile/filter/analyze/lower in Python
emit arm64 code bytes
allocate executable memory through C runtime
attach native entry to code object/state slot
transition state COMPILING -> READY
```

## 6. State machine

Each code object should have a runtime slot with an atomic state.

Suggested states:

```c
typedef enum {
    JIT_EMPTY,
    JIT_COUNTING,
    JIT_QUEUED,
    JIT_COMPILING,
    JIT_READY,
    JIT_DISABLED,
    JIT_FAILED,
} JitState;
```

Initial simple transitions:

```text
EMPTY -> COUNTING
COUNTING -> QUEUED
QUEUED -> COMPILING
COMPILING -> READY
COMPILING -> FAILED
READY -> DISABLED
FAILED -> COUNTING maybe later, but initially terminal
```

The eval-frame fast path should avoid Python calls. It should perform only:

- slot lookup
- atomic state check
- maybe counter increment
- maybe queue push if threshold crossed
- native entry call or default eval

Only one thread should transition a code object to queued/compiling. Other threads should interpret while compilation is in progress.

## 7. Code object metadata

PEP 523 originally contemplated extra data on code objects, but the practical implementation should start with a C-side table keyed by `PyCodeObject *`.

Suggested C-side slot:

```c
typedef struct JitCode {
    PyCodeObject *code;
    _Atomic int state;
    _Atomic uint64_t counter;
    _Atomic uint64_t version;

    void *entry;
    void *code_mem;
    size_t code_size;

    PyObject *py_metadata;
    JitHelpers *helpers;
} JitCode;
```

Questions to settle in implementation:

- strong reference vs weak/invalidation discipline for `PyCodeObject *`
- per-interpreter table vs global table
- how to handle interpreter finalization
- how to handle module unload or code-object collection

Initial simplification: hold a strong ref to compiled code objects and leak generated code memory. This is acceptable for early development.

## 8. C runtime API

The C extension should probably be named something like `paal._rt`.

### 8.1 Installation

```python
paal.install()
paal.uninstall()
paal.is_installed() -> bool
```

The C layer saves the prior eval-frame function and restores it on uninstall.

Initial implementation may refuse to install if another non-default eval-frame hook is already present. Later, chaining may be considered, but hook composition is subtle.

### 8.2 Code info

Expose a stable Python-visible `CodeInfo` snapshot.

```python
@dataclass(frozen=True)
class CodeInfo:
    code: types.CodeType
    argcount: int
    posonlyargcount: int
    kwonlyargcount: int
    nlocals: int
    nlocalsplus: int
    stacksize: int
    flags: int
    bytecode: bytes
    consts: tuple
    names: tuple
    varnames: tuple
    cellvars: tuple
    freevars: tuple
    filename: str
    qualname: str
    firstlineno: int
    exceptiontable: bytes
```

The Python compiler compiles from `CodeInfo`, not from raw C struct offsets.

### 8.3 Helper addresses

```python
paal._rt.get_helper_addrs() -> dict[str, int]
```

Example helpers:

```text
py_incref
py_decref
binary_add
binary_subtract
binary_multiply
load_fast_newref
load_const_newref
store_fast_steal
deopt_from_start
fatal_bad_state
return_null
```

Some helpers can be direct CPython exports. Many should be project-owned C wrappers.

### 8.4 Code memory

```python
mem = paal._rt.CodeMemory(size)
mem.write(offset: int, data: bytes) -> None
mem.make_executable() -> None
mem.addr -> int
mem.size -> int
```

On macOS arm64, this layer owns:

- `mmap`
- `mprotect`
- W^X decisions
- instruction-cache invalidation
- any MAP_JIT complications if they arise in the target environment

The Python assembler should never directly depend on platform executable-memory details.

### 8.5 Attachment

```python
paal._rt.attach_code(code: types.CodeType, mem: CodeMemory, entry_offset: int, metadata: object) -> None
paal._rt.disable_code(code: types.CodeType) -> None
paal._rt.is_compiled(code: types.CodeType) -> bool
```

The attach operation transitions the runtime slot to READY atomically after memory is executable and metadata is complete.

### 8.6 Compilation queue

```python
paal._rt.take_compile_request(timeout: float | None = None) -> types.CodeType | None
paal._rt.enqueue_compile_request(code: types.CodeType) -> bool
```

The eval-frame hook should queue code objects but not run the Python compiler directly.

## 9. Generated-code ABI

Suggested native entry signature:

```c
typedef PyObject *(*jit_entry_t)(
    PyThreadState *tstate,          // arm64 x0
    _PyInterpreterFrame *frame,     // arm64 x1
    JitCode *jc                     // arm64 x2
);
```

Return convention:

- `x0 == PyObject*`: successful result, new reference
- `x0 == NULL`: exception already set

Initial generated code should save callee-saved registers and use a boring ABI-compliant frame.

Suggested register roles on arm64:

```text
x0  incoming arg / return value
x1  incoming frame
x2  incoming JitCode*

x19 pinned PyThreadState*
x20 pinned _PyInterpreterFrame*
x21 pinned JitCode*
x22 pinned helper table pointer
x23-x28 available callee-saved scratch if needed
x16/x17 intra-procedure-call scratch for helper calls
x29 frame pointer
x30 link register
```

Initial prologue shape:

```asm
stp x29, x30, [sp, #-16]!
mov x29, sp
stp x19, x20, [sp, #-16]!
stp x21, x22, [sp, #-16]!
mov x19, x0
mov x20, x1
mov x21, x2
ldr x22, [x21, #JITCODE_HELPERS_OFFSET]
```

Initial epilogue shape:

```asm
ldp x21, x22, [sp], #16
ldp x19, x20, [sp], #16
ldp x29, x30, [sp], #16
ret
```

Stack alignment must remain ABI-compliant. For arm64 Darwin and AAPCS64, keep SP 16-byte aligned across calls.

## 10. Helper-call ABI

Generated code should call helpers using the platform C ABI.

For arm64:

```text
x0..x7 = integer/pointer args
x0 = pointer/integer return
blr x16 or blr loaded-helper-register
```

Prefer a helper table over absolute relocations at first:

```asm
ldr x16, [x22, #HELPER_BINARY_ADD]
blr x16
```

This makes generated code less relocation-heavy and easier to patch/test.

Initial helper signatures might include:

```c
PyObject *jit_load_fast_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index);
PyObject *jit_load_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index);
PyObject *jit_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs);
void jit_decref(PyObject *obj);
void jit_incref(PyObject *obj);
PyObject *jit_deopt_from_start(PyThreadState *tstate, _PyInterpreterFrame *frame, JitCode *jc);
```

It may seem redundant to wrap `Py_IncRef` and `Py_DecRef`, but wrappers give one place to adapt behavior for free-threaded builds and debugging instrumentation.

## 11. Refcount and ownership model

The Python IR should track ownership explicitly from the beginning.

Example:

```python
class RefKind(enum.Enum):
    BORROWED = "borrowed"
    OWNED = "owned"
```

Initial conservative bytecode lowering:

```text
LOAD_FAST
    local slot is borrowed
    INCREF
    push owned PyObject*

LOAD_CONST
    const tuple element is borrowed
    INCREF
    push owned PyObject*

BINARY_OP +
    pop rhs owned
    pop lhs owned
    call jit_binary_add(tstate, lhs, rhs)
    DECREF lhs
    DECREF rhs
    if result NULL: error return
    push result owned

RETURN_VALUE
    pop owned result
    return it as new reference
```

This corresponds to the dumb pseudo-C baseline:

```c
PyObject *a = jit_load_fast_newref(tstate, frame, 0);
if (a == NULL) return NULL;

PyObject *b = jit_load_fast_newref(tstate, frame, 1);
if (b == NULL) {
    Py_DecRef(a);
    return NULL;
}

PyObject *r = jit_binary_add(tstate, a, b);
Py_DecRef(a);
Py_DecRef(b);

if (r == NULL) return NULL;
return r;
```

For `def f(a, b): return a + b`, `LOAD_FAST` cannot normally fail for the arguments, but the helper discipline is useful before expanding to locals that may be unbound.

## 12. Free-threaded safety rules

The initial generated code must follow these rules:

1. Do not hand-edit `ob_refcnt`.
2. Do not hand-read container layout for semantic decisions.
3. Do not mutate Python object internals directly.
4. Do not assume global serialization of Python execution.
5. Do not use non-atomic runtime state transitions.
6. Do not free generated code while any thread could be executing it.
7. Do not expose raw CPython struct offsets to Python codegen except through generated C-provided constants/helpers.
8. Do not call Python compiler code from arbitrary application threads unless the JIT is disabled recursively and the latency tradeoff is intentional.

Initial code memory policy:

```text
allocate -> write -> make executable -> attach -> never free
```

This intentionally leaks memory. It avoids use-after-free races while the execution model is immature.

## 13. Eval-frame reentrancy

Because the compiler is Python, installing a frame-eval hook means the compiler's own Python code would also enter the hook. That must be prevented.

C runtime needs a per-thread or per-thread-state disable depth:

```c
jit_disable_depth++;
// call Python callback or run Python-level queue processing if ever needed
jit_disable_depth--;
```

But the preferred architecture is even cleaner: the eval-frame hook should not call the compiler. It should enqueue a compile request and return to default evaluation.

The single JIT Python thread can run with JIT disabled for itself.

## 14. Compilation policy

Initial policy:

- count calls per code object
- threshold default maybe 10 or 100
- when threshold crossed, transition to QUEUED and enqueue
- JIT thread compiles if bytecode matches tiny whitelist
- unsupported code transitions to FAILED or DISABLED
- failed code simply continues interpreting forever

Compilation should be idempotent and safe under races:

- two app threads may cross threshold around the same time
- only one may enqueue/compile
- other threads interpret
- attach is atomic
- next call sees READY

## 15. Bytecode subset

Initial supported function shape:

```python
def f(a, b):
    return a + b
```

Likely CPython 3.14 logical instructions include something like:

```text
RESUME
LOAD_FAST        0
LOAD_FAST        1
BINARY_OP        +
RETURN_VALUE
```

The compiler must inspect the actual 3.14 bytecode emitted by the target build and whitelist exact forms. Do not assume older CPython bytecode behavior.

Initial supported instructions:

```text
RESUME                 ignored/no-op for initial straight-line native code
LOAD_FAST              newref local load
LOAD_CONST             newref const load, optional
BINARY_OP +            helper call
RETURN_VALUE           return owned value
```

Explicitly unsupported initially:

```text
jumps
loops
calls
attribute loads
global loads
stores, except maybe STORE_FAST later
closures
cell/free vars
exceptions
with blocks
generators
coroutines
comprehensions
pattern matching
unpacking
keyword args
varargs
```

## 16. Deoptimization and fallback

Real deoptimization is hard. It requires reconstructing a CPython frame state at a particular bytecode offset with locals, stack, exception state, and owned references all coherent.

Initial design should avoid real deopt.

Acceptable initial fallback strategies:

1. Only compile functions where all guards occur before side effects.
2. On guard failure, disable compiled entry and call default eval from the beginning.
3. For the first `a + b` target, do not use speculative guards at all; call `PyNumber_Add`-style helper for semantic correctness.
4. Return `NULL` normally on helper error and let CPython exception propagation happen.

Later deopt work can introduce:

- frame-state maps
- bytecode-offset maps
- stack maps
- owned-temp cleanup maps
- safepoints
- guard failure records
- deopt helper that resumes default evaluation at a bytecode offset

## 17. Debuggability

The project should bias heavily toward observability.

Python-side dumps:

```text
CodeInfo dump
bytecode dump
supported/unsupported decision report
stack-effect trace
IR dump
machine-IR dump
arm64 bytes
relocation table
helper table
native entry address
compiled-code state transitions
```

Runtime options:

```python
paal._rt.set_options(
    threshold=10,
    dump_bytecode=True,
    dump_ir=True,
    dump_asm=True,
    dump_bytes=True,
    log_state=True,
)
```

Potential APIs:

```python
paal._rt.is_compiled(f) -> bool
paal._rt.get_state(f) -> str
paal._rt.disasm(f) -> str
paal._rt.dump(f) -> None
paal._rt.disable(f) -> None
```

Native debugger/profiler unwinding through JIT frames is not an initial goal. CPython's own 3.14 JIT documentation calls out native unwinding through JIT frames as a missing feature for its experimental JIT. This project should assume the same or worse at first.

## 18. Architecture-specific plan

### 18.1 Primary: macOS Apple Silicon / arm64

Reasons:

- primary developer machine
- immediate feedback loop matters more than prior x86 familiarity
- arm64 codegen target is clean enough for a small assembler
- CinderX lists macOS/aarch64 as supported, which validates the platform class

Initial C runtime must handle:

- Darwin executable memory
- arm64 instruction-cache invalidation
- ABI-compliant calls
- symbol visibility and extension loading

### 18.2 Immediate next: Linux arm64

Linux arm64 should follow soon after macOS arm64.

The compiler backend can be mostly shared:

- same AArch64 instruction encodings
- same general C ABI ideas
- different executable-memory details
- possibly different cache-flush details
- different build/link flags

### 18.3 Later: Linux amd64

amd64 Linux is useful and important, but not first.

It should be kept in mind architecturally:

- define target-independent IR
- isolate assembler backend
- isolate call-lowering
- isolate register conventions
- avoid baking arm64 assumptions into high-level compiler objects

But do not delay arm64 progress to design a perfect multi-arch framework.

## 19. What we are opting for

### 19.1 Method-at-a-time baseline JIT

Opting for: method/code-object compilation.

Not opting for: tracing JIT initially.

Reason: PEP 523 naturally works at frame/code-object boundaries. A method-at-a-time baseline is the shortest path to proving unmodified CPython functions can be replaced.

### 19.2 Python assembler

Opting for: pure-Python arm64 assembler for the subset needed.

Not opting for: LLVM, DynASM, Keystone, asm subprocess, or external assembler dependency initially.

Reason: zero/low dependency, fast iteration, full control, and enough simplicity for first instructions/calls.

### 19.3 Runtime helper calls

Opting for: dumb helper calls for semantics.

Not opting for: inlining CPython internals or object layouts.

Reason: free-threaded correctness and reduced CPython-private blast radius.

### 19.4 Single JIT thread

Opting for: one serial JIT thread.

Not opting for: parallel compiler workers.

Reason: simpler state machine, simpler Python compiler code, enough to avoid app-thread compilation stalls.

### 19.5 Conservative code lifetime

Opting for: leak generated code memory initially.

Not opting for: code reclamation.

Reason: no-GIL use-after-free races are harder than the initial JIT itself.

### 19.6 C-side helper table

Opting for: C exposes helper addresses.

Not opting for: generated code directly depends on `ctypes.pythonapi` lookups.

Reason: project ABI stability, wrappers, and centralized CPython/free-threaded adaptation.

## 20. What we are opting against

### 20.1 CPython built-in JIT

The project is unrelated to CPython's built-in copy-and-patch experimental JIT. We may learn from it later, but this project uses PEP 523.

### 20.2 Supporting multiple Python versions

No support for CPython < 3.14. Version portability is not worth the early complexity.

Stronger still, in practice: paal pins **one exact patch release** of the free-threaded build (currently 3.14.10t -
see the `ref/cpython` submodule and docs/35), and never the GIL build. The bytecode DSL that pyops reads, and the
internal layouts the runtime and the inline fast paths bake in, only ever have to match that one CPython; moving to a
new patch release is an explicit bump, not a compatibility range.

### 20.3 Stable ABI

No stable ABI or limited API. We need CPython internals.

### 20.4 Full deopt early

No real deoptimization in the first phase. Avoid speculative paths that require it.

### 20.5 Direct object-layout optimization early

No direct `PyLong` internals, no direct dict internals, no direct list internals, no direct type version machinery initially.

### 20.6 Compiler self-hosting

Do not let the JIT compile itself initially. It creates debugging recursion and instability.

## 21. First success definition

The first repo phase is successful when this works on macOS Apple Silicon CPython 3.14 free-threaded:

```python
import paal

paal.install()


def f(a, b):
    return a + b

for _ in range(1000):
    assert f(1, 2) == 3

assert paal.is_compiled(f)
print(paal.disasm(f))
```

And the implementation facts are true:

- `f` is an ordinary CPython function.
- No decorator wrapper is required for execution replacement.
- Calls after compilation enter generated arm64 from the eval-frame hook.
- The generated code calls runtime helpers for loading locals, addition, decref, and returning.
- If addition raises, the exception propagates correctly.
- Unsupported functions continue interpreting.
- The compiler thread can be disabled or shut down cleanly enough for tests.

## 22. Source references

- Python 3.14 What's New: free-threaded support and experimental JIT binary notes: https://docs.python.org/3/whatsnew/3.14.html
- PEP 523, frame evaluation API: https://peps.python.org/pep-0523/
- PEP 703, making the GIL optional: https://peps.python.org/pep-0703/
- CinderX README: https://github.com/facebookincubator/cinderx
