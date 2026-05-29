# Initial Repo Plan: PEP 523 arm64 JIT for `def f(a, b): return a + b`

Status: implementation plan for a fresh git repo  
Primary platform: macOS Apple Silicon / arm64  
Primary Python: CPython 3.14 free-threaded build  
Immediate next platform: Linux arm64  
Later platform: Linux amd64  
Initial target: ordinary CPython function `def f(a, b): return a + b` compiled to generated arm64 code and entered through PEP 523

## 1. Mission for the first repo phase

Build the smallest useful end-to-end system that proves the architecture:

```python
def f(a, b):
    return a + b
```

should become JIT compiled such that future ordinary calls to `f` are evaluated by native arm64 code through CPython's PEP 523 frame-evaluation hook.

This is not a ctypes demo. This is not a wrapper object. This is not a custom function-call API. This is a real eval-frame replacement for an unmodified CPython function.

The native code may be dumb and slow. It should behave like this pseudo-C:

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

This is intentionally conservative:

- locals are loaded as new references
- `+` is implemented by a helper that uses CPython semantics
- operands are decref'd after the helper call
- `NULL` return indicates exception already set
- result is returned as a new reference

The first success is correctness and end-to-end plumbing, not speed.

## 2. Repository shape

Suggested repo layout:

```text
pyjit523/
  pyproject.toml
  README.md
  docs/
    DESIGN.md
    INITIAL_PLAN.md
    NOTES_ARM64.md
    NOTES_CPYTHON_314.md
  src/
    pyjit/
      __init__.py
      api.py
      compiler.py
      codeinfo.py
      options.py
      queue.py
      state.py
      bytecode.py
      ir.py
      lowering.py
      refkind.py
      arch/
        __init__.py
        arm64.py
        arm64_asm.py
        arm64_emit.py
        arm64_dis.py
      runtime.py
      dumps.py
    _pyjitrt/
      pyjitrt.c
      eval_frame.c
      code_table.c
      code_memory.c
      helpers.c
      queue.c
      pyjitrt.h
      cpython_314.h
  tests/
    test_install.py
    test_codeinfo.py
    test_arm64_asm.py
    test_compile_add.py
    test_end_to_end_add.py
  examples/
    add.py
    inspect.py
```

If using setuptools, keep it boring. If using a custom build script, also keep it boring. The project is already doing enough weird things.

Initial packaging need not be pretty. It just needs to build a C extension against the active CPython 3.14 headers.

## 3. Build assumptions

Primary assumptions:

- CPython 3.14 only.
- Free-threaded build is primary.
- macOS Apple Silicon is primary.
- Internal CPython headers are allowed.
- Limited/stable ABI is not used.
- Debug builds are allowed but may need conditional handling.

The build should detect/report:

- Python version
- whether `Py_GIL_DISABLED` is defined
- platform
- architecture
- whether internal headers are found

At import time, `_pyjitrt` should expose something like:

```python
_pyjitrt.get_build_info()
```

Example result:

```python
{
    "python_version": "3.14.x",
    "py_gil_disabled": True,
    "platform": "darwin",
    "machine": "arm64",
    "supports_execmem": True,
    "internal_api": "cpython-3.14",
}
```

## 4. Milestone sequence

Do not skip milestones. Each should have a test or example.

### Milestone 0: empty import

Goal: build and import `_pyjitrt`.

APIs:

```python
import _pyjitrt
_pyjitrt.get_build_info()
```

Test:

```python
def test_import():
    info = _pyjitrt.get_build_info()
    assert info["python_version"].startswith("3.14")
```

### Milestone 1: install eval-frame hook and delegate perfectly

Goal: install PEP 523 hook but always call CPython's default evaluator.

APIs:

```python
_pyjitrt.install()
_pyjitrt.uninstall()
_pyjitrt.is_installed()
```

Test:

```python
def f(a, b):
    return a + b

_pyjitrt.install()
try:
    assert f(1, 2) == 3
finally:
    _pyjitrt.uninstall()
```

Important:

- save previous eval-frame function
- restore it on uninstall
- do not compile anything yet
- do not call Python from the hook yet
- if another hook is installed, initially fail clearly rather than composing hooks

### Milestone 2: code-object table and counters

Goal: eval hook tracks calls per code object, but still always delegates.

APIs:

```python
_pyjitrt.get_code_state(code) -> dict
_pyjitrt.disable_code(code)
```

Behavior:

```text
on frame entry:
  lookup/create slot for code object
  increment counter
  call default eval
```

Test:

```python
def f(a, b):
    return a + b

_pyjitrt.install()
try:
    for _ in range(5):
        f(1, 2)
    state = _pyjitrt.get_code_state(f.__code__)
    assert state["counter"] >= 5
finally:
    _pyjitrt.uninstall()
```

### Milestone 3: compile queue and single JIT thread plumbing

Goal: hook queues hot code objects; Python JIT thread can receive them.

C APIs:

```python
_pyjitrt.take_compile_request(timeout=None) -> code | None
_pyjitrt.enqueue_compile_request(code) -> bool
```

Python APIs:

```python
pyjit.install(threshold=10)
pyjit.shutdown()
```

Initial behavior:

```text
app thread:
  counter crosses threshold
  state COUNTING -> QUEUED
  queue code object
  default eval

jit thread:
  take code object
  mark unsupported/failed for now
```

Test should ensure a code object is observed by the JIT thread without compiling it yet.

### Milestone 4: CodeInfo snapshot

Goal: C exposes enough code-object information for Python to decide whether it can compile.

API:

```python
_pyjitrt.get_code_info(code) -> pyjit.codeinfo.CodeInfo or dict/tuple initially
```

Fields:

```text
code
argcount
posonlyargcount
kwonlyargcount
nlocals
nlocalsplus if available
stacksize
flags
bytecode
consts
names
varnames
cellvars
freevars
filename
qualname
firstlineno
exceptiontable
```

Initial implementation can return a dict, then wrap in a dataclass on the Python side.

Test:

```python
def f(a, b):
    return a + b

ci = _pyjitrt.get_code_info(f.__code__)
assert ci["argcount"] == 2
assert ci["varnames"][:2] == ("a", "b")
assert isinstance(ci["bytecode"], bytes)
```

### Milestone 5: executable memory on macOS arm64

Goal: allocate writable memory, write bytes, make executable, and flush icache.

API:

```python
mem = _pyjitrt.CodeMemory(size)
mem.write(0, code_bytes)
mem.make_executable()
addr = mem.addr
```

For a smoke test, either:

1. emit a native function returning an integer and call it through a C test trampoline, or
2. expose a C function to call a no-arg native pointer with a primitive return type.

Do not involve Python frames yet.

Example native code target:

```c
uint64_t fn(void) { return 42; }
```

Test:

```python
code = assemble_return_42()
mem = _pyjitrt.CodeMemory(len(code))
mem.write(0, code)
mem.make_executable()
assert _pyjitrt.call_u64_func(mem.addr) == 42
```

This is a runtime/memory test, not the actual JIT API.

### Milestone 6: minimal Python arm64 assembler

Goal: emit enough arm64 to implement prologues, epilogues, loads, moves, branches, and helper calls.

Initial assembler features:

```text
ret
mov register/register
mov immediate pointer into register, maybe via literal pool first
stp/ldp pre/post-index for frame save/restore
ldr/str unsigned immediate
cmp immediate/register maybe later
cbz/cbnz
blr register
```

A literal-pool strategy is probably easiest early:

```text
adrp/add or ldr literal -> x16
blr x16
```

But direct `movz/movk` pointer materialization is also okay for a first pass if implemented carefully.

Tests:

- instruction encoding golden tests for a few known instructions
- return-42 native smoke test
- call-C-helper native smoke test

### Milestone 7: helper table

Goal: C exposes helper addresses, and generated code can call a helper.

API:

```python
helpers = _pyjitrt.get_helper_addrs()
```

Initial helpers:

```text
jit_identity_ptr perhaps for smoke tests
jit_return_42 perhaps for smoke tests
jit_load_fast_newref
jit_binary_add
jit_decref
```

Generated code smoke test:

```text
native fn calls helper returning 42
native fn returns 42
```

### Milestone 8: attach native code to a code object but do not generate real add yet

Goal: eval-frame hook enters native code for a specific code object.

Use native code that returns a constant Python object with correct reference ownership.

Possible helper:

```c
PyObject *jit_return_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, JitCode *jc, uint32_t const_index);
```

Or compile:

```python
def g():
    return 42
```

Native code:

```text
load const 42 as new ref via helper
return PyObject*
```

This milestone proves:

- eval-frame hook can select native entry
- native entry receives `tstate`, `frame`, `JitCode*`
- native entry can return a `PyObject*`
- CPython accepts it as the function result

Test:

```python
def g():
    return 42

pyjit.install(threshold=1)
for _ in range(10):
    assert g() == 42
assert pyjit.is_compiled(g)
```

If this milestone is too much detour, skip directly to add, but constant return is an excellent debugging step.

### Milestone 9: compile `def f(a, b): return a + b`

Goal: full initial target.

Python compiler supports exact pattern:

```text
RESUME
LOAD_FAST 0
LOAD_FAST 1
BINARY_OP +
RETURN_VALUE
```

Because actual CPython 3.14 bytecode details may differ, write the matcher based on observed `dis.get_instructions(f)` for the target build. Keep the matcher strict.

Generated native logic:

```text
prologue
call jit_load_fast_newref(tstate, frame, 0) -> x0
if NULL: epilogue_return_null
save a in callee-saved or stack temp
call jit_load_fast_newref(tstate, frame, 1) -> x0
if NULL: decref a; return NULL
save b
call jit_binary_add(tstate, a, b) -> x0
save result
decref a
decref b
if result NULL: return NULL
return result
epilogue
```

Test:

```python
def f(a, b):
    return a + b

pyjit.install(threshold=3)
try:
    for _ in range(20):
        assert f(1, 2) == 3
    assert pyjit.is_compiled(f)
finally:
    pyjit.shutdown()
```

Also test non-int semantics to prove helper semantics:

```python
assert f("a", "b") == "ab"
assert f([1], [2]) == [1, 2]
```

And exception propagation:

```python
class Bad:
    def __add__(self, other):
        raise RuntimeError("boom")

try:
    f(Bad(), Bad())
except RuntimeError as e:
    assert str(e) == "boom"
else:
    raise AssertionError("expected exception")
```

### Milestone 10: basic public Python API

Expose a pleasant surface:

```python
import pyjit

pyjit.install(threshold=10)
pyjit.shutdown()
pyjit.is_compiled(f) -> bool
pyjit.get_state(f) -> dict
pyjit.disable(f)
pyjit.disasm(f) -> str
```

For `disasm`, initially return the Python assembler's own listing, not necessarily true native disassembly.

## 5. C runtime components

### 5.1 `eval_frame.c`

Responsibilities:

- install/uninstall eval-frame hook
- save previous hook
- delegate to previous/default evaluator
- lookup `JitCode` by `PyCodeObject *`
- call native entry when READY
- count calls
- enqueue hot code object
- obey JIT-disabled depth

Pseudo-code:

```c
static PyObject *
pyjit_eval_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag)
{
    if (jit_is_disabled_for_thread(tstate)) {
        return default_eval(tstate, frame, throwflag);
    }

    PyCodeObject *co = frame_get_code(frame);
    JitCode *slot = jit_table_get_or_create(co);

    int state = atomic_load(&slot->state);
    if (state == JIT_READY) {
        jit_entry_t entry = atomic_load(&slot->entry);
        return entry(tstate, frame, slot);
    }

    if (state == JIT_COUNTING) {
        uint64_t n = atomic_fetch_add(&slot->counter, 1) + 1;
        if (n >= jit_threshold) {
            if (cas_state(slot, JIT_COUNTING, JIT_QUEUED)) {
                jit_queue_push(co);
            }
        }
    }

    return default_eval(tstate, frame, throwflag);
}
```

Exact CPython 3.14 function names/signatures must be verified in the active source tree/headers.

### 5.2 `code_table.c`

Responsibilities:

- map `PyCodeObject *` to `JitCode *`
- atomic state
- counters
- attach/disable operations
- debug state export

Initial simplification:

- one global table per interpreter or process
- coarse lock around table mutation
- atomic state fields for fast checks
- strong ref to code object after slot creation
- no deletion

### 5.3 `queue.c`

Responsibilities:

- thread-safe queue of code objects for compiler thread
- condition variable or CPython lock/cond equivalents
- `take_compile_request`
- `enqueue_compile_request`

Initial simplification:

- queue holds strong refs to code objects
- boundedness not required initially
- duplicate queueing prevented by state machine

### 5.4 `code_memory.c`

Responsibilities:

- allocate writable pages
- write bytes
- make executable
- invalidate instruction cache
- expose address and size
- keep object alive while code is attached

Initial policy:

- no freeing generated code pages after attach
- `CodeMemory` owns raw memory
- attached `JitCode` holds a strong reference to `CodeMemory` or equivalent

macOS arm64 considerations:

- use page-aligned `mmap`
- use `mprotect` from writable to executable or appropriate platform-specific path
- flush instruction cache after writing before execution
- keep implementation isolated so MAP_JIT/hardened-runtime changes are localized

### 5.5 `helpers.c`

Responsibilities:

- provide generated-code helper functions
- wrap CPython C API functions
- centralize free-threaded safety decisions
- centralize private frame access

Initial helpers:

```c
PyObject *jit_load_fast_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index);
PyObject *jit_load_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index);
PyObject *jit_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs);
void jit_incref(PyObject *obj);
void jit_decref(PyObject *obj);
PyObject *jit_deopt_from_start(PyThreadState *tstate, _PyInterpreterFrame *frame, JitCode *jc);
```

`jit_binary_add` initially just calls CPython semantics:

```c
PyObject *jit_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;
    return PyNumber_Add(lhs, rhs);
}
```

### 5.6 `cpython_314.h`

Responsibilities:

- isolate all CPython-private version-specific access
- frame code pointer access
- localsplus access
- consts access if needed
- default eval declaration/wrapper
- eval-frame install/get/set declarations/wrappers

Do not scatter CPython private layout assumptions throughout the C codebase.

## 6. Python compiler components

### 6.1 `codeinfo.py`

Dataclass wrapper around C-provided code info.

```python
@dataclass(frozen=True)
class CodeInfo:
    code: types.CodeType
    argcount: int
    nlocals: int
    stacksize: int
    flags: int
    bytecode: bytes
    consts: tuple
    names: tuple
    varnames: tuple
    filename: str
    qualname: str
    firstlineno: int
    exceptiontable: bytes
```

### 6.2 `bytecode.py`

Use `dis.get_instructions` initially.

Important: CPython 3.14 bytecode is not older CPython bytecode. Keep the matcher strict and test against the active interpreter.

Example:

```python
def normalized_instructions(code: types.CodeType) -> list[Instr]:
    return [Instr.from_dis(i) for i in dis.get_instructions(code)]
```

For the first target, do not build a general bytecode parser unless needed.

### 6.3 `compiler.py`

High-level entry:

```python
def compile_code(ci: CodeInfo) -> CompiledCode | None:
    instrs = normalized_instructions(ci.code)
    if matches_add_function(instrs):
        return compile_add_function(ci, instrs)
    return None
```

Strict matcher:

```python
def matches_add_function(instrs):
    # allow harmless RESUME/CACHE-ish details only after observing 3.14 behavior
    # require exactly LOAD_FAST 0, LOAD_FAST 1, BINARY_OP +, RETURN_VALUE shape
```

### 6.4 `ir.py`

Initial IR can be tiny:

```python
@dataclass(frozen=True)
class LoadFast:
    index: int

@dataclass(frozen=True)
class BinaryAdd:
    pass

@dataclass(frozen=True)
class ReturnValue:
    pass
```

But it should include ownership annotations early.

### 6.5 `arm64_asm.py`

Implement minimal assembler.

Useful primitives:

```python
class Asm:
    def label(self, name): ...
    def b(self, label): ...
    def cbz(self, rt, label): ...
    def mov_reg(self, dst, src): ...
    def ldr_imm(self, rt, rn, imm): ...
    def str_imm(self, rt, rn, imm): ...
    def stp_pre(self, rt, rt2, rn, imm): ...
    def ldp_post(self, rt, rt2, rn, imm): ...
    def blr(self, rn): ...
    def ret(self): ...
    def load_u64(self, rt, value): ...
```

Start with little-endian 32-bit instruction words appended to a `bytearray`.

### 6.6 `arm64_emit.py`

Lower IR/pattern directly to assembler.

Initial implementation can be direct pattern code, not a general backend:

```python
def emit_add_function(ci, helpers, offsets) -> bytes:
    a = Asm()
    emit_prologue(a)
    emit_load_fast_newref(a, 0)
    emit_load_fast_newref(a, 1)
    emit_binary_add(a)
    emit_decrefs(a)
    emit_return(a)
    return a.finish()
```

### 6.7 `runtime.py`

Python wrapper around `_pyjitrt`.

Responsibilities:

- start/stop JIT thread
- read compile requests
- call compiler
- attach compiled code
- manage options
- blacklist pyjit modules

Pseudo-code:

```python
class JitRuntime:
    def start(self):
        _pyjitrt.install()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        _pyjitrt.set_thread_jit_disabled(True)
        while not self._stop:
            co = _pyjitrt.take_compile_request(timeout=0.1)
            if co is None:
                continue
            self._compile_one(co)

    def _compile_one(self, co):
        ci = CodeInfo.from_raw(_pyjitrt.get_code_info(co))
        compiled = compiler.compile_code(ci)
        if compiled is None:
            _pyjitrt.mark_failed(co, "unsupported")
            return
        _pyjitrt.attach_code(co, compiled.mem, compiled.entry_offset, compiled.metadata)
```

## 7. Generated code for add

### 7.1 Logical generated code

For `def f(a, b): return a + b`, generated native code should implement:

```c
PyObject *entry(PyThreadState *tstate, _PyInterpreterFrame *frame, JitCode *jc)
{
    PyObject *a = jit_load_fast_newref(tstate, frame, 0);
    if (a == NULL) {
        return NULL;
    }

    PyObject *b = jit_load_fast_newref(tstate, frame, 1);
    if (b == NULL) {
        jit_decref(a);
        return NULL;
    }

    PyObject *r = jit_binary_add(tstate, a, b);

    jit_decref(a);
    jit_decref(b);

    if (r == NULL) {
        return NULL;
    }

    return r;
}
```

### 7.2 Register plan

Use callee-saved registers for owned temporaries:

```text
x19 = tstate
x20 = frame
x21 = JitCode*
x22 = helper table
x23 = owned a
x24 = owned b
x25 = result temporary
x16 = helper call target
```

Save/restore x19-x24 in prologue/epilogue.

### 7.3 Helper call sequence

Call `jit_load_fast_newref(tstate, frame, index)`:

```text
x0 = x19          ; tstate
x1 = x20          ; frame
x2 = index
x16 = helpers.load_fast_newref
blr x16
x0 = PyObject* or NULL
```

Check NULL:

```text
cbz x0, error_label
```

Call `jit_binary_add(tstate, a, b)`:

```text
x0 = x19
x1 = x23
x2 = x24
x16 = helpers.binary_add
blr x16
x25 = x0
```

Call decref:

```text
x0 = x23
x16 = helpers.decref
blr x16

x0 = x24
x16 = helpers.decref
blr x16
```

Return:

```text
x0 = x25
cbz x0, return_null
branch epilogue
```

### 7.4 Error paths

Cases:

1. `load a` returns NULL -> return NULL.
2. `load b` returns NULL -> decref a -> return NULL.
3. `binary_add` returns NULL -> decref a and b -> return NULL.

For `f(a, b)`, load failures should not happen for arguments, but the paths are useful and validate cleanup.

## 8. Bytecode matcher details

The matcher should be strict and transparent.

It should produce a decision report:

```python
UnsupportedReason(
    code=f.__code__,
    reason="expected LOAD_FAST 0 at position 1, got LOAD_GLOBAL",
    instructions=[...],
)
```

Initial accepted shape should probably ignore `RESUME` and maybe cache-related instructions if they appear through the chosen disassembly path. But do not accept broad patterns.

Example matcher pseudo-code:

```python
def strip_ignorable(instrs):
    return [i for i in instrs if i.opname not in {"RESUME", "CACHE"}]


def match_add(instrs):
    xs = strip_ignorable(instrs)
    if len(xs) != 4:
        return None
    if xs[0].opname != "LOAD_FAST" or xs[0].arg != 0:
        return None
    if xs[1].opname != "LOAD_FAST" or xs[1].arg != 1:
        return None
    if xs[2].opname != "BINARY_OP" or xs[2].argrepr != "+":
        return None
    if xs[3].opname != "RETURN_VALUE":
        return None
    return AddFunctionPlan(lhs=0, rhs=1)
```

But verify 3.14 `dis` behavior on the exact interpreter.

## 9. Public API for initial repo

Minimal public API:

```python
import pyjit

pyjit.install(threshold=10, dump=False)
pyjit.shutdown()
pyjit.is_installed() -> bool
pyjit.is_compiled(func_or_code) -> bool
pyjit.get_state(func_or_code) -> dict
pyjit.disable(func_or_code) -> None
pyjit.disasm(func_or_code) -> str
```

Example:

```python
import pyjit

pyjit.install(threshold=3, dump=True)


def f(a, b):
    return a + b

for _ in range(10):
    assert f(1, 2) == 3

print(pyjit.get_state(f))
print(pyjit.disasm(f))
pyjit.shutdown()
```

## 10. Testing plan

### 10.1 Unit tests

- import/build info
- install/uninstall delegate
- call counters
- queue behavior
- CodeInfo snapshot
- arm64 instruction encodings
- CodeMemory return-42 smoke test
- helper table contains expected keys
- compiler rejects unsupported code
- compiler accepts add function

### 10.2 End-to-end tests

```python
def test_add_ints():
    def f(a, b):
        return a + b
    pyjit.install(threshold=1)
    try:
        for _ in range(5):
            assert f(1, 2) == 3
        assert pyjit.is_compiled(f)
    finally:
        pyjit.shutdown()
```

```python
def test_add_strings():
    def f(a, b):
        return a + b
    pyjit.install(threshold=1)
    try:
        for _ in range(5):
            assert f("a", "b") == "ab"
        assert pyjit.is_compiled(f)
    finally:
        pyjit.shutdown()
```

```python
def test_add_exception():
    class Bad:
        def __add__(self, other):
            raise RuntimeError("boom")

    def f(a, b):
        return a + b

    pyjit.install(threshold=1)
    try:
        for _ in range(5):
            try:
                f(Bad(), Bad())
            except RuntimeError as e:
                assert str(e) == "boom"
            else:
                raise AssertionError("expected RuntimeError")
    finally:
        pyjit.shutdown()
```

### 10.3 Stress-ish tests

Free-threaded sanity:

```python
def f(a, b):
    return a + b

pyjit.install(threshold=10)

# Start several Python threads calling f.
# Compilation should happen once.
# Other threads should keep interpreting while compilation is pending.
# After READY, calls should succeed concurrently.
```

Initial expectation is correctness, not speed.

## 11. Development workflow

Recommended command flow:

```sh
python3.14t -m venv .venv
. .venv/bin/activate
python -m pip install -e .
python -m pytest -q
python examples/add.py
```

Useful environment flags:

```sh
PYJIT523_THRESHOLD=1
PYJIT523_DUMP=1
PYJIT523_DISABLE=1
PYJIT523_LOG=1
```

Recommended examples:

```text
examples/add.py       end-to-end add demo
examples/inspect.py   dump bytecode/codeinfo/IR/arm64
examples/stress.py    simple multi-threaded free-threaded smoke
```

## 12. Debug logging

Logging categories:

```text
install
frame
state
queue
compile
bytecode
ir
asm
memory
attach
entry
helper
error
```

Keep logs optional. The eval-frame fast path must not produce logs by default.

Example debug output:

```text
[pyjit] install eval-frame hook
[pyjit] code f: counter 3 crossed threshold, queued
[pyjit] compile f: accepted add pattern
[pyjit] asm f: 184 bytes, 0 relocations, 7 helper calls
[pyjit] attach f: entry=0x... state=READY
[pyjit] enter f: native
```

## 13. Common failure modes

### 13.1 Crash after returning from native code

Likely causes:

- returned borrowed reference instead of new reference
- decref'd result before return
- stack pointer not restored/aligned
- callee-saved register not restored
- wrong native entry signature

### 13.2 Exception swallowed or wrong exception

Likely causes:

- helper returned NULL but generated code continued
- generated code returned non-NULL while exception set
- helper cleared or overwrote exception
- decref path called Python API after exception in a surprising way

### 13.3 Random crash under threads

Likely causes:

- non-atomic state transition
- code memory freed/reused
- table mutation without lock
- compiler attached partially initialized code
- generated code touched object internals unsafely

### 13.4 Works on normal CPython but not free-threaded

Likely causes:

- assumed GIL-protected object state
- direct refcount manipulation
- borrowed reference lifetime mistake exposed by true concurrency
- global runtime variable not atomic or locked

### 13.5 Infinite recursion / compiler compiles itself

Likely causes:

- JIT disabled-depth not applied to JIT thread
- pyjit modules not blacklisted
- eval hook calls Python compiler directly without disabling JIT

## 14. Immediate implementation order for a code agent

A code agent should proceed in this order:

1. Create repo skeleton and buildable C extension `_pyjitrt`.
2. Implement `_pyjitrt.get_build_info()`.
3. Implement install/uninstall eval-frame hook that only delegates.
4. Add call counters and code-state table.
5. Add compile queue and Python JIT thread, but compile nothing.
6. Add `CodeInfo` snapshot.
7. Add macOS arm64 executable-memory object.
8. Add primitive native-call smoke test returning `42`.
9. Add minimal arm64 assembler in Python.
10. Add helper-address table and helper-call smoke test.
11. Add attach-code path and native entry for `def g(): return 42` if useful.
12. Add exact bytecode matcher for `def f(a, b): return a + b`.
13. Emit native arm64 for pseudo-C add function.
14. Attach compiled add code and enter it through eval-frame hook.
15. Add exception and multi-thread smoke tests.
16. Clean up public API and docs.

## 15. Hard boundaries for the initial phase

Do not implement these yet:

- tracing JIT
- optimizer
- integer fast path
- object-layout specialization
- inline caches
- deoptimization to arbitrary bytecode offset
- code memory reclamation
- multiple compiler threads
- decorators as required mechanism
- non-arm64 backend
- support for many bytecodes

These are tempting distractions. The first target is end-to-end eval-frame native execution of the add function.

## 16. Acceptance criteria

The first repo phase is complete when all of this is true on macOS Apple Silicon CPython 3.14 free-threaded:

```python
import pyjit

pyjit.install(threshold=3)


def f(a, b):
    return a + b

for _ in range(20):
    assert f(1, 2) == 3

assert pyjit.is_compiled(f)
assert f("a", "b") == "ab"

pyjit.shutdown()
```

And:

- no wrapper function is involved
- PEP 523 hook enters generated native arm64 code
- generated code uses helper calls, not direct object internals
- exception propagation works for `__add__` raising
- unsupported functions run under the interpreter
- compiler runs in the JIT thread, not synchronously in app-thread frame entry
- the same source tree has a plausible path to Linux arm64 next

## 17. Later immediate next steps after success

After `f(a, b): return a + b` works:

1. Port executable memory/cache flush to Linux arm64.
2. Add CI or at least documented Linux arm64 test path.
3. Add `LOAD_CONST` and `def g(): return 42` if not already done.
4. Add `BINARY_OP -` and `*` via helpers.
5. Add straight-line `STORE_FAST` local temporaries.
6. Add simple comparisons and conditional returns.
7. Add a tiny type-specialized int add fast path guarded by exact type checks, but only if fallback is safe.
8. Start designing real deopt/frame-state maps.

## 18. Source references

- Python 3.14 What's New: free-threaded support and experimental JIT binary notes: https://docs.python.org/3/whatsnew/3.14.html
- PEP 523, frame evaluation API: https://peps.python.org/pep-0523/
- PEP 703, making the GIL optional: https://peps.python.org/pep-0703/
- CinderX README: https://github.com/facebookincubator/cinderx
