# Near-Pure-Python CPython Bytecode JIT Design Notes

**Target:** CPython **3.14.5 only**, one exact CPython minor/micro version at a time.  
**Primary goal:** a Python bytecode JIT for mostly-pure-Python code, initially function/code-object based, with a two-JIT-tier shape: a simple C1-like baseline compiler that also profiles, and a later C2-like optimizing compiler that consumes those profiles.  
**Major design requirement from day one:** engineer toward **inlining**, even if the first working compiler does not inline yet.  
**Stretch goal:** on-stack replacement, but not in the near term.

This document is intended to bootstrap future conversations and implementation sessions. It assumes CPython internals are fair game and that version portability is deliberately *not* a first-order goal. The premise is that the JIT targets one exact CPython bytecode dialect at a time, so it can use exact opcode semantics, exact exception table layout, and exact frame/runtime details for that version.

---

## 1. Scope and constraints

The design target is not a general Python implementation, not a source-to-source compiler, and not a NumPy/Numba-style static subset compiler. It is a JIT for CPython bytecode, probably integrated through CPython frame evaluation / eval-frame machinery or another CPython-internal hook.

The useful simplification is:

```text
Only target CPython 3.14.5.
Do not attempt cross-version bytecode compatibility.
Do not attempt to support arbitrary bytecode mutations from all possible producers at first.
Do not require the first backend to be globally optimizing.
Do require correct deopt/frame reconstruction discipline early.
```

Targeting one exact version radically reduces the worst bytecode problem: CPython bytecode is not a stable public IR. The stdlib `dis` module is useful for inspection, and `dis.stack_effect()` exposes stack effects including branch-sensitive behavior via its `jump` parameter, but the bytecode format and opcode set change across CPython versions. The 3.14 `dis` docs are therefore reference material, not a portability guarantee. See the `dis` documentation for bytecode inspection and stack effect behavior: <https://docs.python.org/3/library/dis.html>.

CPython 3.14 also has an experimental built-in JIT in official macOS and Windows binaries; it can be tested with `PYTHON_JIT=1`, and source builds can use `--enable-experimental-jit=yes-off`. That JIT is useful to study as an integration and maintainability signal, but it is more conservative than the HotSpot/V8/Cinder-like architecture envisioned here. See the 3.14 release notes and PEPs 744/774: <https://docs.python.org/3/whatsnew/3.14.html>, <https://peps.python.org/pep-0744/>, <https://peps.python.org/pep-0774/>.

---

## 2. The core pipeline

The basic frontend pipeline is:

```text
CPython code object
  -> exact 3.14.5 bytecode decoder
  -> instruction list
  -> CFG / basic blocks
  -> exception edges from co_exceptiontable
  -> stack-to-register lowering
  -> block-argument SSA HIR
  -> tier-specific lowering / profiling / optimization
```

The important conceptual fact: CPython bytecode is a **stack machine**, while the proposed optimization IR should be **SSA-like** and register/value based.

So the central translation is:

```text
bytecode operand stack slots
  -> abstract stack values
  -> SSA values
  -> block parameters / edge arguments at control-flow joins
```

For valid CPython bytecode, normal control-flow predecessors of a join should agree on stack height. They need not agree on stack *values*. That mismatch is exactly what SSA merge values represent.

---

## 3. Bytecode decoding

Start with an instruction abstraction close to `dis.Instruction`, but do not let `dis` objects leak through the rest of the compiler.

Example shape:

```python
@dataclass(frozen=True)
class BcInstr:
    offset: int
    opcode: int
    opname: str
    arg: int | None
    argval: object
    starts_line: int | None
    is_jump_target: bool
```

For a serious implementation, build a hand-authored CPython-3.14.5 opcode table. That table should include:

```text
opcode name
operand decode semantics
normal stack effect
jump-taken stack effect, if different
jump-not-taken stack effect, if different
whether it terminates a block
whether it can raise
whether it is pure / side-effect-free under specific guards
lowering function to HIR
exception behavior category
```

`dis.stack_effect()` is useful as a verifier, but not sufficient as a lowering description. For IR generation, you need the full pop/push schema, not just the net stack delta.

For example:

```text
LOAD_CONST       [] -> [const]
LOAD_FAST        [] -> [local]
STORE_FAST       [value] -> []
BINARY_OP        [lhs, rhs] -> [result]
POP_JUMP_IF_*    [cond] -> [] with two successors
FOR_ITER         branch-sensitive stack behavior
CALL             consumes callable/args/protocol-specific stack layout, pushes result
```

The compiler should probably ignore or normalize interpreter-mechanics opcodes early where appropriate, such as cache or resume-related instructions, depending on exactly how CPython 3.14.5 presents the bytecode stream. But do this only after writing exact tests against 3.14.5 disassemblies.

---

## 4. CFG construction

Basic block starts:

```text
offset 0
every jump target
instruction after a terminator
exception handler target
exception region boundaries, if block-level exception metadata must be uniform
```

Block terminators include returns, raises, unconditional jumps, conditional jumps, iteration terminators such as `FOR_ITER`, and any version-specific opcodes in 3.14.5 that affect control flow.

A first CFG builder can use rules like:

```text
RETURN_VALUE / RAISE_VARARGS / RERAISE
    no normal successors

unconditional jump
    successor = jump target

conditional jump
    successors = jump target and fallthrough

FOR_ITER-like op
    successors = loop body and exhausted/fallthrough target, with different edge states

ordinary instruction at block end
    successor = next block
```

But this should become a table-driven implementation tied to the exact opcode table.

---

## 5. Exception edges and CPython 3.11+ zero-cost exceptions

Since Python 3.11, exception handling is represented using a **zero-cost exception table** rather than visible `SETUP_FINALLY`-style control-flow opcodes. CPython’s internal documentation describes the exception table and its role in zero-cost exception handling: <https://github.com/python/cpython/blob/main/InternalDocs/exception_handling.md>.

This matters a lot. A bytecode CFG built only from visible branch opcodes is incomplete.

Conceptually, exception table entries describe:

```text
protected bytecode range [start, end)
handler target
stack depth to restore
lasti flag / handler metadata
```

The JIT should treat protected ranges as having exceptional exits to handler blocks. A simple initial model:

```text
for each basic block:
    if block overlaps protected range:
        block has exceptional successor = handler target
```

A better model splits blocks at exception-region boundaries so that each block has uniform exception metadata. This is usually worth doing because lowering, scheduling, and deopt metadata become cleaner.

For optimization, do not pretend all bytecodes are equally exceptional. Classify operations:

```text
cannot_raise:
    e.g. some constants, safe local loads, stack shuffles

may_raise:
    calls, attribute access, binary operations, subscripts, imports, iterator advancement, etc.

always_raises:
    explicit raise instructions
```

Even when an instruction can raise, the optimizing compiler may decide the exceptional path is cold and lower it as an uncommon exit, provided deopt/frame reconstruction is correct.

---

## 6. Stack-to-register lowering

During lowering, maintain an abstract frame state:

```python
@dataclass
class FrameState:
    stack: list[Value]
    locals: dict[int, Value]
    cells: dict[int, Value]
    # plus exception state / block state / metadata as needed
```

Each bytecode instruction consumes abstract stack values and produces SSA values.

Example:

```python
def lower_BINARY_OP(instr, state):
    rhs = state.stack.pop()
    lhs = state.stack.pop()
    out = new_value()
    emit(BinaryOp(result=out, op=instr.arg, lhs=lhs, rhs=rhs))
    state.stack.append(out)
```

For straight-line bytecode:

```python
def f(a, b):
    return a + b
```

Bytecode-ish shape:

```text
LOAD_FAST a
LOAD_FAST b
BINARY_OP +
RETURN_VALUE
```

Mechanical HIR:

```text
v0 = load_fast a
v1 = load_fast b
v2 = binary_op + v0, v1
return v2
```

With local promotion, the incoming function arguments are already SSA values:

```text
entry(a0, b0):
    v0 = add a0, b0
    return v0
```

---

## 7. Local variables: memory slots vs promoted SSA values

There are two main ways to model Python locals.

### 7.1 Locals as frame-memory slots

`LOAD_FAST` and `STORE_FAST` remain explicit memory-like operations:

```text
store_fast y, v1
v2 = load_fast y
```

This is simpler and closer to CPython. It is useful for a baseline compiler and for edge cases involving frame introspection.

### 7.2 Locals promoted to SSA values

Track each fast local as part of the abstract state:

```text
STORE_FAST y  => state.locals[y] = v
LOAD_FAST y   => push state.locals[y]
```

At joins, differing incoming local values become block parameters.

Example:

```python
def h(x):
    if x:
        y = 1
    else:
        y = 2
    return y
```

Block-argument SSA:

```text
entry(x0):
    br x0, then, else

then:
    jump join(1)

else:
    jump join(2)

join(y0):
    return y0
```

Promotion is better for optimization, but Python semantics complicate it:

```text
DELETE_FAST
LOAD_FAST_CHECK / unbound local behavior
locals()
exec/eval
sys._getframe()
trace/profile hooks
cell/free variables
exception variables
```

A pragmatic design is to use promoted locals for ordinary optimized code, while retaining enough deopt metadata to reconstruct real CPython frame locals. In code that uses hostile introspection or dynamic local mutation, tier down, deopt, or compile conservatively.

---

## 8. Block-argument SSA vs explicit phi SSA

### 8.1 Explicit phi form

Classic SSA represents merge values using `phi` instructions at the top of the destination block:

```text
entry:
    br cond, then, else

then:
    v1 = const 1
    jump join

else:
    v2 = const 2
    jump join

join:
    v3 = phi [then: v1], [else: v2]
    return v3
```

The `phi` means: if control came from `then`, use `v1`; if it came from `else`, use `v2`.

LLVM IR uses explicit phi nodes. LLVM describes its IR as an SSA-based representation in the LangRef: <https://llvm.org/docs/LangRef.html>.

### 8.2 Block-argument form

Block-argument SSA treats blocks like small functions. Values are passed by predecessor terminators:

```text
entry:
    br cond, then, else

then:
    v1 = const 1
    jump join(v1)

else:
    v2 = const 2
    jump join(v2)

join(v3):
    return v3
```

The block parameter `v3` is morally equivalent to the explicit phi:

```text
v3 = phi [then: v1], [else: v2]
```

### 8.3 Why block arguments fit bytecode

A bytecode lowering pass naturally computes edge states:

```text
current abstract frame state
  -> execute bytecode instruction(s)
  -> send resulting stack/locals state to successor block
```

Block args let the IR directly model that:

```text
pred1 leaves stack: [a]
pred2 leaves stack: [b]

pred1:
    jump join(a)

pred2:
    jump join(b)

join(tos):
    ...
```

With explicit phis, the same state has to be reconstructed at the destination:

```text
join:
    tos = phi [pred1: a], [pred2: b]
    ...
```

Both are equivalent, but block args keep edge-specific data on the edge/terminator, which is usually easier during stack-machine translation.

### 8.4 CFG editing advantage

With explicit phis:

```text
join:
    x = phi [A: a], [B: b], [C: c]
    y = phi [A: d], [B: e], [C: f]
```

If you redirect or delete predecessor `B`, you must update every phi in `join`.

With block args:

```text
A:
    jump join(a, d)
B:
    jump join(b, e)
C:
    jump join(c, f)

join(x, y):
    ...
```

Redirecting `B` mostly means updating `B`'s terminator. Edge-local information stays edge-local.

### 8.5 Loops are especially clear

For:

```python
def sum_to(n):
    i = 0
    acc = 0
    while i < n:
        acc = acc + i
        i = i + 1
    return acc
```

Block-argument SSA:

```text
entry(n):
    jump loop(i=0, acc=0)

loop(i, acc):
    cond = lt i, n
    br cond, body, exit(acc)

body:
    acc2 = add acc, i
    i2 = add i, 1
    jump loop(i2, acc2)

exit(result):
    return result
```

The loop-carried state is explicit in the backedge call:

```text
jump loop(i2, acc2)
```

### 8.6 Parallel semantics

Both explicit phis and block arguments have parallel semantics.

This matters for swaps:

```text
jump B(y1, x1)

B(x2, y2):
    ...
```

All arguments are evaluated in the predecessor's old environment before control transfers. Lowering out of SSA may require parallel-copy resolution, including temporary registers/slots for cycles.

### 8.7 Critical edges

If an edge goes from a block with multiple successors to a block with multiple predecessors, it is a critical edge. When lowering block args or phis to machine code, copies often need to live “on the edge.” If no physical block exists there, split the edge:

```text
A:
    br cond, A_to_B, C

A_to_B:
    jump B(args)
```

This issue exists for explicit phis too.

### 8.8 Recommendation

Use block-argument SSA internally.

Optionally implement a view/pass to convert block args to explicit phis if a backend or analysis wants that form.

Core invariant:

```text
Every block declares exactly the values it needs from predecessors.
Every predecessor terminator supplies exactly those values.
```

Verifier shape:

```python
for block in blocks:
    for pred in preds[block]:
        args = pred.term.args_for_successor(block.id)
        assert len(args) == len(block.params)
```

Avoid passing every local to every block forever. Initially, over-passing all live frame slots is acceptable. Eventually, compute precise block live-ins:

```text
block parameters = stack slots and local/cell values read before redefinition
```

---

## 9. Suggested IR layering

Do not go straight from raw CPython bytecode to a fancy optimizing graph. Use layers.

### 9.1 Bytecode CFG

Close to CPython:

```text
BcBlock:
    BcInstr...
    normal successors by bytecode offset
    exception successors from exception table
```

### 9.2 Stack IR or normalized bytecode IR

Still stack-like, but no longer full of CPython dispatch details:

```text
push_const 1
push_fast x
binary_op +
pop_fast y
```

This layer is optional, but helpful if CPython opcode details are noisy.

### 9.3 HIR: block-argument SSA

Register/value based:

```text
block(x, y):
    z = py_binary_add x, y
    guard_exact_type z, int, snapshot
    jump next(z)
```

HIR should include:

```text
typed values, initially mostly PyObject*
explicit guards
explicit deopt snapshots
explicit exception edges
explicit reference ownership / refcount effects, at least before lowering
explicit side-effect/effect ordering model
source bytecode offset metadata
inlined frame metadata, even before inlining is implemented
```

### 9.4 LIR

Lowered, machine-near IR:

```text
register allocation candidates
calling convention details
slow-path calls
refcount operations
spill/fill decisions
machine condition branches
safepoint/deopt maps
```

Do not make LLVM IR the semantic optimizer IR. LLVM can be a backend experiment, but Python needs high-level guards, deopt snapshots, frame reconstruction, exception semantics, and refcount reasoning before lowering.

---

## 10. Tiering model

The intended execution stack:

```text
Tier 0: CPython interpreter / specializing interpreter
Tier 1: baseline JIT, C1/Sparkplug-like
Tier 2: optimizing JIT, initially Maglev/C2-like, possibly Sea-of-Nodes-like later
```

Even if one calls it a “two-tier JIT,” the runtime effectively has three execution tiers because the interpreter remains Tier 0.

### 10.1 Tier 1 / C1 responsibilities

C1 should not merely remove interpreter dispatch. It should be:

```text
baseline native execution
inline-cache host
profile collector
deopt metadata generator
semantic proving ground
```

C1 should compile quickly and preserve a near-bytecode shape. It should lower bytecode to HIR and then to simple native code without expensive global optimization.

C1 records profiles such as:

```text
function/code-object invocation counts
loop backedge counts
edge execution counts
branch taken/not-taken counts
opcode specialization hit/miss counts
receiver exact type at LOAD_ATTR / LOAD_METHOD
attribute descriptor kind
callee object identity at CALL
argument type tuples at CALL
binary op lhs/rhs exact type pairs
global/module dict version assumptions
builtin dict/version assumptions
iterator kind at FOR_ITER
exception taken counts
guard failure counts
```

The big win is that C1 creates a safe runtime substrate: executable code, inline caches, counters, snapshots, and deopt exits.

### 10.2 Tier 2 / C2 responsibilities

C2 consumes C1 profiles and produces specialized code:

```text
inline Python callees
specialize LOAD_ATTR / LOAD_METHOD
specialize CALL
specialize BINARY_OP
hoist guards
fold stable globals/builtins behind guards
unbox locals temporarily
remove redundant checks
eliminate refcount pairs where legal
virtualize short-lived tuples/lists/frames where possible
sink allocations
turn cold exception paths into uncommon exits
```

C2 is allowed to be aggressive because it can deopt.

### 10.3 Compilation policy

Do not compile top-tier code too early. Profiling is not just for hotness; it guides speculative optimization. HotSpot’s tiered compilation model is useful here: it has an interpreter plus C1 and C2 compilers, and compilation can proceed concurrently while execution continues in the existing version. See Microsoft’s OpenJDK tiered compilation overview: <https://devblogs.microsoft.com/java/how-tiered-compilation-works-in-openjdk/>.

A useful principle from HotSpot C2 is that compiling too early can produce code that immediately deoptimizes because the profiles are not mature. See this C2 introduction for that observation: <https://eme64.github.io/blog/2024/12/24/Intro-to-C2-Part01.html>.

---

## 11. Inlining as a day-one design constraint

Inlining is not merely an optimization pass. It affects the entire runtime representation.

From day one, the IR and deopt metadata should support:

```text
multiple logical Python frames inside one compiled native frame
deopt snapshots with an inlined-frame stack
source bytecode offset per logical frame
fast locals per logical frame
operand stack per logical frame
cell/free variable state per logical frame
active exception state where relevant
exception propagation through inlined frames
reference ownership across inlined boundaries
```

A deopt snapshot should not be designed as:

```text
resume code object f at bytecode offset 42
```

It should be designed as:

```text
physical native frame corresponds to logical frame stack:
    frame g at offset 18
        locals...
        stack...
    inlined frame f at offset 42
        locals...
        stack...
    inlined frame h at offset 10
        locals...
        stack...
```

Example data model:

```python
@dataclass(frozen=True)
class DeoptValue:
    kind: Literal[
        "constant",
        "ssa_value",
        "stack_slot",
        "register",
        "materialized_object",
        "optimized_away",
    ]
    payload: object

@dataclass(frozen=True)
class DeoptFrame:
    code: CodeId
    bytecode_offset: int
    locals: tuple[DeoptValue, ...]
    stack: tuple[DeoptValue, ...]
    cells: tuple[DeoptValue, ...]
    # exact 3.14.5 exception/block state model TBD

@dataclass(frozen=True)
class DeoptSnapshot:
    frames: tuple[DeoptFrame, ...]
```

Tier 1 snapshots can contain one logical Python frame. The data model should already support multiple frames so C2 inlining does not require a rewrite.

Inlining is likely the optimization that makes the whole project worthwhile. Without inlining, calls remain opaque. With inlining, downstream optimizations can see attribute loads, arithmetic, allocations, predictable branches, and refcount traffic inside callees.

---

## 12. Guards, deoptimization, and snapshots

A speculative Python JIT needs guards:

```text
guard_exact_type(obj, PyLong_Type, snapshot)
guard_dict_version(globals, version, snapshot)
guard_callable_identity(func, expected, snapshot)
guard_no_overflow_or_deopt(...)
guard_attr_cache_valid(...)
```

A guard failure exits optimized code and reconstructs a valid interpreter-visible state. That may mean:

```text
return to CPython interpreter
return to tier 1 code
execute a cold slow path
count failure and eventually recompile
blacklist a specialization
```

The PyPy/RPython JIT documentation is useful for the guard/bridge mental model: it describes traces as SSA sequences and says branching is done with guards that exit the trace; failing guards can later receive “bridges.” See <https://rpython.readthedocs.io/en/latest/jit/backend.html>.

LuaJIT is also instructive. Public LuaJIT IR notes describe guards as leading to possible side exits, and Cloudflare’s LuaJIT writeup emphasizes that LuaJIT IR instructions are SSA values with types, enabling optimizations like DCE, allocation sinking, type narrowing, and strength reduction. See <https://github.com/tarantool/tarantool/wiki/LuaJIT-SSA-IR> and <https://blog.cloudflare.com/luajit-hacking-getting-next-out-of-the-nyi-list/>.

LuaJIT snapshot restoration is conceptually relevant: side exits need enough snapshot information to restore the interpreter stack/state. See <https://github.com/tarantool/tarantool/wiki/LuaJIT-Allocation-Sinking-Optimization>.

For CPython, the deopt invariant is stricter because object ownership and frame semantics matter:

```text
At every guard, call, exception edge, and safepoint,
the JIT must be able to reconstruct a correct CPython frame stack
with correct object ownership.
```

This invariant is more important than any individual optimization.

---

## 13. Reference counting and effects

CPython semantics mean refcounting is semantically visible in edge cases. `Py_DECREF` can run finalizers, weakref callbacks, or arbitrary Python indirectly. Attribute access, binary ops, comparison, iteration, and calls can execute arbitrary Python.

Therefore, the IR needs an explicit effect model.

A conservative early approach:

```text
all generic Python operations are effectful
all decrefs are effectful unless proven otherwise
all calls are effectful and may raise
loads/stores of Python object fields require explicit dependency modeling
```

A later approach can classify operations:

```text
pure under guards
read-only under guards
may allocate but not call Python
may decref but object known immortal/non-finalizable
may call arbitrary Python
may raise
```

Effect tokens are a good bridge toward possible Sea-of-Nodes later:

```text
e1, v = load_attr(e0, obj, "x")
e2    = guard_exact_type(e1, obj, C, snapshot)
e3, r = binary_add(e2, a, b)
```

This keeps scheduling legal. Without a disciplined effect model, a Sea-of-Nodes graph will either reorder unsafely or serialize everything and lose most of its value.

---

## 14. Inline caches and Python-specific specialization

The first major wins in a Python JIT probably come from inline caches, not heroic loop optimization.

High-value specialization sites:

```text
LOAD_ATTR
LOAD_METHOD
CALL
BINARY_OP
LOAD_GLOBAL / builtins fallback
FOR_ITER
BINARY_SUBSCR / subscript-like operations, depending 3.14.5 opcode set
COMPARE_OP
CONTAINS_OP
```

Pyston is a good Python-specific analog. Its baseline JIT writeup emphasizes inline caches in both baseline and LLVM tiers, and notes they removed dynamic dictionary lookups and extra branching. See <https://blog.pyston.org/2016/06/30/baseline-jit-and-inline-caches/>. Dropbox’s original Pyston introduction also discusses hidden classes and inline caches for Python attribute/method lookup: <https://dropbox.tech/infrastructure/introducing-pyston-an-upcoming-jit-based-python-implementation>.

For CPython 3.14.5, the exact guard substrate needs investigation. Historical public dict version tags from PEP 509 were later rescinded as a public/private field story by PEP 699, which says the private field became an implementation detail and had been superseded by alternatives. See <https://peps.python.org/pep-0509/> and <https://peps.python.org/pep-0699/>. For this project, since internals are allowed and only one exact CPython version is targeted, the right answer is to inspect CPython 3.14.5’s actual dict/type/cache invalidation machinery and wrap it behind a JIT-local dependency API.

Do not let optimizations directly depend everywhere on raw CPython struct fields. Instead create a dependency layer:

```text
Dependency:
    exact type object unchanged
    type version/tag unchanged
    module globals lookup unchanged
    builtin lookup unchanged
    descriptor resolution unchanged
    function code object unchanged
    callable vectorcall entry unchanged
```

Then implement that layer using 3.14.5 internals.

---

## 15. Function-at-a-time vs tracing

The recommended primary compilation unit is **function/code-object-at-a-time**, not trace-first.

Reasons:

```text
natural fit for CPython code objects
natural fit for PEP 523-style eval-frame hooks
easier inlining model
easier exception model
easier debug/deopt frame reconstruction
easier code cache ownership
easier integration with call-site profiling
```

PEP 523 introduced a per-interpreter frame evaluation function pointer and a code-object extra-data mechanism, which is exactly the kind of hook historically used by CPython JIT experiments and tools such as TorchDynamo. See <https://peps.python.org/pep-0523/>. PyTorch’s developer discussion notes that Dynamo uses PEP 523 to intercept CPython frames and analyze bytecode before evaluation: <https://dev-discuss.pytorch.org/t/supporting-dynamo-in-python-3-11-cpython-frame-evaluation/1425>.

Trace JIT concepts are still useful:

```text
hot loops
branch-biased paths
side exits
bridges
constant promotion
path-local specialization
```

But trace-first architecture makes Python function inlining, exception handling, and frame reconstruction harder. A good long-term hybrid would be:

```text
C2 method compiler builds function-level SSA.
Hot loops inside the function may get trace-like specialization.
Frequent guard exits may compile side continuations/bridges later.
```

---

## 16. Analog systems to study

### 16.1 Cinder / CinderX

Cinder/CinderX is the closest semantic analog. Cinder was Meta’s CPython fork with runtime optimizations including a JIT, targeted at Instagram’s Django workload; CinderX is the extension-oriented continuation. See <https://github.com/facebookincubator/cinderx>.

Design lessons to copy conceptually:

```text
CPython-specific method JIT
bytecode-to-register HIR
explicit Python runtime semantics
refcount-aware lowering
guards and deopt metadata
Python-specific specialization
```

Do not blindly copy version assumptions or workload-specific decisions.

### 16.2 HotSpot C1/C2

HotSpot is the best model for tiering discipline:

```text
interpreter
C1 baseline/profiled compilation
C2 optimizing compilation
background compilation
code versioning
deoptimization
uncommon traps
profile-guided inlining
```

OpenJDK tiered compilation is a useful operational model because methods can continue running in an existing form while another compiled version is produced. See <https://devblogs.microsoft.com/java/how-tiered-compilation-works-in-openjdk/>.

### 16.3 V8 Ignition/Sparkplug/Maglev/TurboFan

V8’s modern tiering stack is highly relevant for dynamic languages:

```text
Ignition interpreter
Sparkplug baseline compiler
Maglev fast optimizing compiler
TurboFan top-tier optimizing compiler
```

Sparkplug is described by V8 as a fast non-optimizing compiler; Maglev sits between Sparkplug and TurboFan as a fast optimizing compiler that generates “good enough code, fast enough.” See <https://v8.dev/blog/sparkplug> and <https://v8.dev/blog/maglev>.

TurboFan is V8’s optimizing compiler and historically used Sea-of-Nodes. See <https://v8.dev/docs/turbofan>.

One interesting recent caution: V8 has been moving away from Sea-of-Nodes in parts of its pipeline toward a more traditional CFG IR called Turboshaft, citing compiler-engineering tradeoffs. See <https://v8.dev/blog/leaving-the-sea-of-nodes>. The takeaway is not “Sea-of-Nodes bad”; it is “Sea-of-Nodes is expensive machinery and not automatically the right first optimizer IR.”

### 16.4 Pyston

Pyston is valuable for Python-specific inline-cache thinking. It demonstrates the importance of attribute/method/global specialization in real Python workloads. See <https://blog.pyston.org/2016/06/30/baseline-jit-and-inline-caches/> and <https://dropbox.tech/infrastructure/introducing-pyston-an-upcoming-jit-based-python-implementation>.

### 16.5 PyPy

PyPy is valuable for guards, bridges, tracing concepts, and snapshot/deopt discipline. Even if this project is not trace-first, PyPy’s mental model of guards and bridges is directly relevant. See <https://rpython.readthedocs.io/en/latest/jit/backend.html>.

### 16.6 LuaJIT

LuaJIT is the compactness/pragmatism north star: typed SSA trace IR, guards, side exits, snapshots, allocation sinking, and ruthless simplicity. But Python is not Lua. Avoid copying trace-first architecture too early.

Useful references:

- LuaJIT SSA IR notes: <https://github.com/tarantool/tarantool/wiki/LuaJIT-SSA-IR>
- Cloudflare LuaJIT IR/SSA writeup: <https://blog.cloudflare.com/luajit-hacking-getting-next-out-of-the-nyi-list/>
- LuaJIT allocation sinking and snapshot restore: <https://github.com/tarantool/tarantool/wiki/LuaJIT-Allocation-Sinking-Optimization>

### 16.7 Graal / Sea-of-Nodes

Sea-of-Nodes is attractive for an eventual top-tier optimizer because Python optimization is full of interdependent data/control/effect dependencies:

```text
this attribute load depends on object type/version/descriptor state
this call depends on callee identity and argument shapes
this binary op depends on operand exact types
this global lookup depends on namespace stability
this decref may execute finalizer code
this allocation may be virtualizable
this exception edge may be cold/uncommon
```

However, start with block-argument SSA. Add explicit effect chains. Then consider a graph overlay or true Sea-of-Nodes later.

---

## 17. Recommended architecture

North-star architecture:

```text
CPython 3.14.5 code object
    |
    v
BytecodeCFG
    exact bytecode + exact exception table
    |
    v
HIR
    block-arg SSA
    PyObject-typed initially
    explicit guards
    explicit snapshots
    explicit refcount/effect ops
    exception edges
    source offsets
    inlined-frame-capable metadata
    |
    +--> C1 lowering
    |       simple native code
    |       inline caches
    |       profiling
    |       full snapshots
    |
    +--> C2 importer
            consumes C1 profiles
            inlines callees
            specializes ops
            optimizes guards/refcounts/effects
            lowers to LIR
            emits native code + deopt maps
```

Slogan:

```text
C1 proves the runtime machinery.
C2 exploits the runtime machinery.
Inlining proves whether the whole project is worth it.
```

---

## 18. Data model sketches

### 18.1 Blocks and terminators

```python
@dataclass(frozen=True)
class Value:
    id: int
    typ: "TypeInfo"

@dataclass
class Block:
    id: BlockId
    params: list[Value]
    ops: list[Op]
    term: Term

@dataclass
class Jump:
    target: BlockId
    args: list[Value]

@dataclass
class Branch:
    cond: Value
    true_target: BlockId
    true_args: list[Value]
    false_target: BlockId
    false_args: list[Value]

@dataclass
class Return:
    value: Value | None

@dataclass
class Raise:
    exc: Value
```

### 18.2 Guards

```python
@dataclass
class GuardExactType(Op):
    obj: Value
    typ: PyTypeObjectRef
    snapshot: DeoptSnapshot

@dataclass
class GuardCallableIdentity(Op):
    func: Value
    expected: PyObjectRef
    snapshot: DeoptSnapshot

@dataclass
class GuardDependency(Op):
    dependency: RuntimeDependency
    snapshot: DeoptSnapshot
```

### 18.3 Calls

```python
@dataclass
class PyCall(Op):
    result: Value
    callee: Value
    args: tuple[Value, ...]
    kwargs: tuple[tuple[str, Value], ...]
    may_raise: bool
    normal_effect_in: Effect
    normal_effect_out: Effect
    exception_target: BlockId | None
    exception_args: list[Value]
```

Modern CPython call bytecode has protocol details (`PUSH_NULL`, method-call handling, `KW_NAMES`, `PRECALL`/`CALL`-like staging depending exact version). Do not let those details permanently define the optimizer IR. Lower bytecode accurately, then normalize call shapes.

### 18.4 Refcount/effect ops

```python
@dataclass
class IncRef(Op):
    obj: Value

@dataclass
class DecRef(Op):
    obj: Value
    may_call_python: bool
    effect_in: Effect
    effect_out: Effect
```

A later optimizer may eliminate or move refcount operations only when ownership and finalizer/callback semantics allow it.

---

## 19. Milestone plan

### Milestone 0: exact bytecode inspection harness

- Pin to CPython 3.14.5.
- Generate disassembly fixtures for small functions.
- Parse code object metadata.
- Parse exception tables.
- Build exact opcode table.
- Verify stack effects against `dis.stack_effect()` where possible.

### Milestone 1: straight-line HIR

Support:

```python
def f(a, b):
    return a + b
```

Produce block-arg SSA for a single block. No branches. No exceptions beyond conservative fallback.

### Milestone 2: normal CFG and branches

Support:

```python
if/else
while loops
boolean branches
simple returns
```

Implement block params for stack/local joins.

### Milestone 3: baseline C1 codegen

- Generate executable code for simple HIR.
- Handle Python object calling convention.
- Emit simple guards and slow exits.
- Emit deopt snapshots, initially one logical frame.
- Return to interpreter on unsupported operations.

### Milestone 4: inline caches and profiles

Implement C1 ICs for:

```text
LOAD_GLOBAL
LOAD_ATTR
LOAD_METHOD
CALL
BINARY_OP
FOR_ITER
```

Record feedback for C2.

### Milestone 5: exception table correctness

- Correct exceptional CFG.
- Correct handler entry state.
- Correct deopt into exception handlers.
- Treat cold exceptions as side exits where possible.

### Milestone 6: C2 importer

- Rebuild HIR using C1 feedback.
- Add typed guards.
- Specialize operations.
- Hoist simple guards.
- Remove redundant loads/checks.

### Milestone 7: inlining

- Inline monomorphic Python calls.
- Store inlined frame stack in snapshots.
- Handle returns and exceptions from inlined callees.
- Add inlining budget and failure diagnostics.

### Milestone 8: refcount optimization

- Track ownership more precisely.
- Eliminate adjacent incref/decref pairs.
- Sink/defer decrefs where legal.
- Keep finalizer/callback semantics safe.

### Milestone 9: allocation virtualization / object materialization

- Virtualize short-lived tuples/lists/frames where safe.
- Materialize virtual objects in deopt snapshots.

### Milestone 10: OSR / trace-like hot loop specialization

Stretch goal:

- Enter optimized loop code from interpreter/tier1 mid-frame.
- Map live interpreter frame state into compiled loop header params.
- Compile side exits/bridges for common guard failures.

---

## 20. Design choices to avoid

Avoid these early architectural mistakes:

```text
baseline compiler with no deopt metadata
optimizer that assumes no future inlining
snapshot model that can represent only one Python frame
IR that hides refcount effects until too late
IR that cannot model exception edges precisely
LLVM IR as the primary semantic optimizer IR
trace-only architecture from day one
explicit phi SSA as the mutable core CFG form
raw CPython internal fields spread through all optimizer passes
```

In particular, do not postpone deopt/snapshot design. A JIT can be slow at first and still be useful; a JIT that cannot reconstruct correct frames is structurally unsound.

---

## 21. The key invariants

### 21.1 Block-argument SSA invariant

```text
Every block declares the values it needs from predecessors.
Every predecessor terminator supplies exactly those values.
Arguments are evaluated in the predecessor environment before transfer.
```

### 21.2 Deopt invariant

```text
At every guard, call, exception edge, and safepoint,
the JIT can reconstruct a correct CPython frame stack
with correct object ownership.
```

### 21.3 Effect invariant

```text
No operation that may observe or trigger Python-visible effects
is reordered across another effect unless the optimizer has proof/guards
that the reordering is legal.
```

### 21.4 Version/dependency invariant

```text
Every optimized assumption about Python runtime state
has an explicit dependency or guard,
and every dependency has a defined invalidation/deopt behavior.
```

---

## 22. Open research/design questions

These are intentionally left unresolved for follow-up conversations:

1. What exact CPython 3.14.5 hook should be used: PEP 523 eval-frame, patched internal dispatch, or a custom extension-level path?
2. What exact machine-code backend should come first: hand-emitted aarch64, C/stencil compilation, libgccjit, LLVM as backend only, DynASM-like emitter, or something else?
3. What is the minimum deopt state needed for CPython 3.14.5 frames, including exception state?
4. How should frame introspection be handled: deopt on access, conservative compilation, or partial materialization?
5. Which CPython 3.14.5 dict/type/global invalidation mechanisms are stable enough internally to build guards on?
6. How explicit should refcount ownership be in HIR vs LIR?
7. How should cold exception paths be represented: normal exceptional CFG edges, deopt exits, or hybrid?
8. How should code invalidation interact with object lifetime and code object destruction?
9. What exact inlining policy should be used for first C2: monomorphic only, small functions only, no closures initially?
10. How much of C1 and C2 should share the same HIR implementation?

---

## 23. References

- CPython `dis` module documentation: <https://docs.python.org/3/library/dis.html>
- Python 3.14 release notes, experimental JIT: <https://docs.python.org/3/whatsnew/3.14.html>
- PEP 744, JIT Compilation: <https://peps.python.org/pep-0744/>
- PEP 774, Removing LLVM requirement for JIT builds: <https://peps.python.org/pep-0774/>
- CPython internal exception handling notes: <https://github.com/python/cpython/blob/main/InternalDocs/exception_handling.md>
- PEP 523, frame evaluation API: <https://peps.python.org/pep-0523/>
- PyTorch developer discussion on Dynamo and PEP 523: <https://dev-discuss.pytorch.org/t/supporting-dynamo-in-python-3-11-cpython-frame-evaluation/1425>
- CinderX repository: <https://github.com/facebookincubator/cinderx>
- Pyston baseline JIT and inline caches: <https://blog.pyston.org/2016/06/30/baseline-jit-and-inline-caches/>
- Dropbox Pyston introduction: <https://dropbox.tech/infrastructure/introducing-pyston-an-upcoming-jit-based-python-implementation>
- OpenJDK tiered compilation overview: <https://devblogs.microsoft.com/java/how-tiered-compilation-works-in-openjdk/>
- HotSpot C2 introduction: <https://eme64.github.io/blog/2024/12/24/Intro-to-C2-Part01.html>
- V8 Sparkplug: <https://v8.dev/blog/sparkplug>
- V8 Maglev: <https://v8.dev/blog/maglev>
- V8 TurboFan docs: <https://v8.dev/docs/turbofan>
- V8 leaving Sea-of-Nodes / Turboshaft discussion: <https://v8.dev/blog/leaving-the-sea-of-nodes>
- RPython/PyPy JIT backend docs: <https://rpython.readthedocs.io/en/latest/jit/backend.html>
- LuaJIT SSA IR notes: <https://github.com/tarantool/tarantool/wiki/LuaJIT-SSA-IR>
- Cloudflare LuaJIT IR writeup: <https://blog.cloudflare.com/luajit-hacking-getting-next-out-of-the-nyi-list/>
- LuaJIT allocation sinking and snapshots: <https://github.com/tarantool/tarantool/wiki/LuaJIT-Allocation-Sinking-Optimization>
- LLVM Language Reference Manual: <https://llvm.org/docs/LangRef.html>
- PEP 509, dictionary versioning: <https://peps.python.org/pep-0509/>
- PEP 699, removing public/private reliance on dict version field: <https://peps.python.org/pep-0699/>
