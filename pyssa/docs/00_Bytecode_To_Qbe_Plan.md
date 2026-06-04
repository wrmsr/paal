# Bytecode To QBE IR Plan

## 1. Project Context

This subproject implements the first compiler frontend stage for `pyssa`: a
translation from CPython 3.14 bytecode to a block-oriented intermediate
representation that can later be lowered to QBE.

The target workload is ordinary application Python, not math kernels. The
compiler should therefore be built around Python object semantics, calls,
attribute access, globals, branches, exceptions, and eventual deoptimization.
Vector math and numerical specialization are not v1 goals.

The version target is intentionally narrow:

```text
CPython 3.14.5 only for the first implementation.
No compatibility layer for older bytecode.
No attempt to accept arbitrary third-party bytecode producers at first.
```

The implementation should assume CPython internals are fair game. Portability
across Python versions is not a design goal.

## 2. QBE Positioning

QBE is the low-level backend target, not the semantic Python optimizer IR.

QBE gives us a compact and hackable backend with:

- block-based control flow;
- `w`, `l`, `s`, and `d` base types;
- pointers represented as integer longs on 64-bit targets;
- explicit loads, stores, calls, comparisons, phis, and jumps;
- C ABI lowering;
- SSA construction from non-SSA temporaries;
- copy propagation, load optimization, GVN, GCM, spilling, register allocation,
  and architecture backends.

Important QBE docs and source files:

- `qbe/doc/il.txt`
- `qbe/doc/abi.txt`
- `qbe/doc/llvm.txt`
- `qbe/doc/rv64.txt`
- `qbe/all.h`
- `qbe/ops.h`
- `qbe/ssa.c`
- `qbe/main.c`

QBE's surface IL is SSA-flavored but deliberately forgiving. Temporaries can be
reassigned in frontend input, and QBE's `ssa()` pass inserts phis and renames
definitions internally. That is useful, but we should not rely on it as the only
model for Python bytecode translation. Python stack and local state should be
made explicit in our own IR first.

The first implementation may emit textual QBE IL as a smoke-test and debugging
format. Long term, the JIT should build QBE's in-memory `Fn`, `Blk`, `Phi`, and
`Ins` structures directly or a modified equivalent.

## 3. Core Design Decision

Use three layers:

```text
CPython code object
    -> exact 3.14.5 bytecode decoder
    -> Bytecode CFG
    -> Python-aware block-argument HIR
    -> QBE projection for supported subsets
```

Do not lower raw bytecode directly to QBE. QBE does not model the key Python
semantic machinery we will need for a serious JIT:

- operand stack and fast-local reconstruction;
- borrowed vs owned object references;
- exception table edges;
- deopt snapshots;
- inlined Python frame stacks;
- Python-visible effects;
- refcount side effects;
- inline-cache dependencies;
- runtime invalidation.

Those belong in the Python HIR. QBE should see a lowered projection after the
Python semantics have been made explicit.

## 4. V1 End State

V1 should produce a rigorously verified block IR from real CPython 3.14.5 code
objects and should lower a restricted subset to QBE IL.

V1 should handle functions like:

```python
def add(a, b):
    return a + b


def choose(x):
    if x:
        y = 1
    else:
        y = 2
    return y


def sum_to(n):
    i = 0
    acc = 0
    while i < n:
        acc = acc + i
        i = i + 1
    return acc
```

The output should be stable, inspectable, and testable:

- bytecode instruction dump;
- bytecode CFG dump;
- HIR dump with block parameters and edge arguments;
- verifier errors for unsupported or inconsistent bytecode;
- QBE IL dump for supported subsets.

V1 does not need to produce executable JIT code. It should make code generation
the next obvious step.

## 5. Bytecode Decoder

The decoder should read `code.co_code` directly. The `dis` module is useful as a
test oracle, not as the compiler's core data model.

Initial instruction model:

```python
@dataclass(frozen=True)
class BcInstr:
    offset: int
    opcode: int
    opname: str
    arg: int | None
    size: int
    cache_size: int
    argval: object | None
    starts_line: bool
    line_number: int | None
    positions: object | None
```

The decoder must preserve bytecode offsets exactly. Inline caches are part of
the bytecode address space and affect jump targets. The compiler can skip them
semantically, but it must account for their bytes.

Use CPython 3.14.5's opcode metadata as the source of truth:

- `opcode.opmap`
- `opcode.opname`
- `opcode._inline_cache_entries`
- `opcode._cache_format`
- `opcode._specialized_opmap`

For v1, reject instrumented or already-specialized bytecode unless explicitly
normalized. Do not silently compile bytecode with unknown opcode semantics.

## 6. Initial Opcode Scope

V1 should support a small but extensible table-driven subset.

No-op and interpreter mechanics:

- `RESUME`
- `CACHE`
- `NOP`
- `NOT_TAKEN`

Constants and locals:

- `LOAD_CONST`
- `LOAD_SMALL_INT`
- `LOAD_FAST`
- `LOAD_FAST_BORROW`
- `LOAD_FAST_CHECK`
- `STORE_FAST`
- `DELETE_FAST`, initially as unsupported with a precise diagnostic

3.14 superinstructions:

- `LOAD_FAST_LOAD_FAST`
- `LOAD_FAST_BORROW_LOAD_FAST_BORROW`
- `STORE_FAST_LOAD_FAST`
- `STORE_FAST_STORE_FAST`

Stack manipulation:

- `POP_TOP`
- `COPY`
- `SWAP`
- `PUSH_NULL`, initially represented for call normalization

Operations:

- `TO_BOOL`
- `UNARY_NOT`
- `UNARY_NEGATIVE`
- `UNARY_INVERT`
- `BINARY_OP`
- `COMPARE_OP`
- `IS_OP`

Control flow:

- `RETURN_VALUE`
- `JUMP_FORWARD`
- `JUMP_BACKWARD`
- `JUMP_BACKWARD_NO_INTERRUPT`
- `POP_JUMP_IF_FALSE`
- `POP_JUMP_IF_TRUE`
- `POP_JUMP_IF_NONE`
- `POP_JUMP_IF_NOT_NONE`

Represent but do not fully optimize yet:

- `LOAD_GLOBAL`
- `LOAD_ATTR`
- `CALL`
- `CALL_KW`
- `CALL_FUNCTION_EX`

For represented-but-not-lowered operations, the HIR should still be correct and
effectful. QBE projection can reject them until helper-call lowering exists.

## 7. Opcode Table

Every opcode entry should describe more than net stack effect:

```python
@dataclass(frozen=True)
class OpcodeSpec:
    name: str
    opcode: int
    kind: OpcodeKind
    cache_entries: int
    has_arg: bool
    terminator: bool
    fallthrough: bool
    may_raise: RaiseKind
    stack_effect: StackEffectSpec
    normalize: NormalizeFn | None
    lower: LowerFn | None
```

`dis.stack_effect()` can be used in tests to verify the table, but it is not a
lowering description. Lowering needs explicit pop and push schemas, including
branch-specific stack behavior.

Superinstructions should either have direct specs or normalize to primitive
micro-ops before HIR lowering. The preferred v1 approach is:

```text
Decode real opcode
    -> normalize to one or more bytecode micro-ops
    -> lower micro-ops to HIR
```

Keep the original offset on normalized micro-ops for diagnostics and snapshots.

## 8. Exception Table Handling

CPython 3.11+ uses zero-cost exception tables. A bytecode CFG based only on
visible jumps is incomplete.

Implement our own parser for `code.co_exceptiontable` using the CPython 3.14.5
varint format:

```text
start = varint * 2
length = varint * 2
end = start + length
target = varint * 2
depth_lasti = varint
depth = depth_lasti >> 1
lasti = bool(depth_lasti & 1)
```

Use `dis._parse_exception_table()` only as a test oracle.

Initial model:

- Split bytecode blocks at exception region boundaries.
- Give each block uniform exception metadata.
- Attach exceptional successors from protected blocks to handler blocks.
- Mark each HIR op as `cannot_raise`, `may_raise`, or `always_raises`.

V1 may reject lowering exception handlers to QBE, but it should still build and
verify the exceptional CFG.

## 9. Bytecode CFG

Basic block starts:

- offset `0`;
- every visible jump target;
- instruction after a terminator;
- exception handler target;
- exception protected-range start and end offsets.

Terminator rules:

- `RETURN_VALUE`: no normal successors;
- unconditional jump: one target successor;
- conditional jump: jump target and fallthrough successor;
- ordinary block end: fallthrough successor;
- unsupported terminator: precise compile rejection.

CFG invariants:

- Every non-return block has valid successors.
- Every successor starts at a decoded instruction offset.
- No block overlaps incompatible exception metadata.
- Dead blocks may exist in bytecode but should be clearly marked or pruned.

## 10. Python HIR

Use block-argument SSA internally.

Core invariant:

```text
Every block declares exactly the values it needs from predecessors.
Every predecessor terminator supplies exactly those values.
Arguments are evaluated in the predecessor environment before transfer.
```

Suggested model:

```python
@dataclass(frozen=True)
class Value:
    id: int
    typ: TypeInfo


@dataclass
class HirBlock:
    id: BlockId
    bytecode_offset: int
    params: list[Value]
    ops: list[HirOp]
    term: HirTerm


@dataclass
class FrameState:
    stack: list[Value]
    locals: list[Value | Unbound]
    cells: list[Value | Unbound]
```

All Python object values should initially have a `PyObject*`-like type. More
specific types and guards can be introduced later.

HIR should preserve:

- source bytecode offset;
- line and position metadata when available;
- stack/local/cell state at block boundaries;
- may-raise metadata;
- effect ordering;
- future deopt snapshot hooks.

## 11. Stack And Local Lowering

During HIR construction, simulate the Python frame:

```text
LOAD_FAST x      -> push local[x]
STORE_FAST x     -> local[x] = pop()
BINARY_OP +      -> rhs = pop(); lhs = pop(); push py_binary_op(lhs, rhs)
RETURN_VALUE     -> return pop()
```

Fast locals should be promoted into HIR values by default. This is better for
optimization and makes block joins explicit.

Unbound behavior must remain correct:

- `LOAD_FAST_BORROW` can assume a bound local when CPython semantics do.
- `LOAD_FAST_CHECK` must model possible unbound-local failure.
- `DELETE_FAST` should initially force rejection or a conservative state.

At joins, merge the values needed by the destination block. The first v1 can
over-pass stack and live locals, then later shrink block parameters using
live-in analysis.

## 12. HIR Operation Classes

Initial operation families:

```text
Const
LoadLocal
StoreLocal, if we keep explicit local ops in dumps
PyUnaryOp
PyBinaryOp
PyCompareOp
PyIsOp
PyToBool
PyLoadGlobal
PyLoadAttr
PyCall
Guard, placeholder only
Snapshot, placeholder only
```

Terminators:

```text
Jump(target, args)
Branch(cond, true_target, true_args, false_target, false_args)
Return(value)
Raise(value), initially mostly for explicit raise support later
Unsupported(reason)
```

Effect model:

- Generic Python operations are effectful.
- Generic Python operations may raise unless proven otherwise.
- Reference ownership metadata should be represented even if v1 does not
  optimize refcounts.
- Future deopt snapshots should be attachable to every guard, call, may-raise
  op, and safepoint.

## 13. QBE Projection

The first QBE projection is intentionally conservative.

Mapping:

```text
HIR PyObject*        -> QBE l
HIR bool/int branch  -> QBE w condition feeding jnz
HIR block params     -> QBE phi instructions
HIR constants        -> QBE constants or helper-loaded PyObject pointers
HIR generic py op    -> QBE call to runtime helper
HIR return object    -> QBE ret l
```

For v1, it is acceptable to lower Python operations as helper calls:

```text
py_binary_add(lhs: PyObject*, rhs: PyObject*) -> PyObject*
py_to_bool(obj: PyObject*) -> int
py_compare_op(lhs, rhs, op) -> PyObject* or int depending normalization
```

QBE can optimize around calls only modestly, but this projection validates:

- block structure;
- phi lowering;
- QBE type choices;
- call ABI shape;
- branch lowering;
- textual IL generation.

The projection must reject unsupported HIR explicitly. Silent partial lowering
is not allowed.

## 14. QBE Phi Strategy

HIR block arguments become QBE phis:

```text
pred1:
    jmp @join

pred2:
    jmp @join

@join
    %x =l phi @pred1 %a, @pred2 %b
```

QBE's own SSA construction can repair non-SSA temporaries, but for values that
come from Python stack/local joins, emitting explicit phis is clearer and easier
to test.

Do not emit QBE phis unless the input is known to satisfy QBE's phi invariants:

- phi appears at the top of a block;
- every predecessor has exactly one phi entry;
- phi operand type matches the target type;
- start block has no incoming phi.

## 15. Verification

Verifier passes are part of v1, not optional polish.

Bytecode verifier:

- offsets are contiguous and instruction sizes are correct;
- cache spans match CPython metadata;
- jump targets resolve;
- exception table ranges resolve;
- unsupported opcodes are reported with offsets and names.

CFG verifier:

- successors and predecessors agree;
- block starts are valid;
- no block has mixed exception metadata;
- each terminator matches its successor count.

Stack/HIR verifier:

- no stack underflow;
- branch predecessors agree on successor stack height;
- block parameter arity matches all incoming edge args;
- values are defined before use;
- local unbound state is explicit;
- every may-raise op has exception behavior metadata.

QBE projection verifier:

- every HIR value lowered to QBE has a valid QBE type;
- every QBE block has a terminator;
- QBE phis match predecessor lists;
- generated IL can be parsed by `qbe` when the binary is available.

## 16. Testing Strategy

Use small real Python functions as fixtures. Tests should compile code objects,
not hand-authored pseudo-bytecode.

Initial fixture categories:

- straight-line return;
- constants and small ints;
- local load/store;
- binary ops;
- comparisons;
- if/else;
- while loop with backedge;
- unbound local rejection;
- unsupported opcode rejection;
- exception table parsing;
- try/except CFG construction, even if QBE lowering rejects it;
- simple global, attr, and call represented in HIR.

For each fixture, assert:

- decoded bytecode summary;
- CFG block structure;
- HIR dump;
- verifier success or precise verifier failure;
- QBE dump for supported cases.

Use `dis` as an oracle in tests:

- instruction offsets and names;
- cache sizes;
- stack effects where applicable;
- exception table entries.

## 17. Proposed Package Layout

Initial files:

```text
pyssa/
    __init__.py
    pyver.py
    bytecode.py
    opcodes.py
    exception_table.py
    bytecode_cfg.py
    hir.py
    lower.py
    verify.py
    qbe.py
    dumps.py

pyssa/tests/
    test_bytecode.py
    test_exception_table.py
    test_cfg.py
    test_hir.py
    test_qbe.py
```

Responsibilities:

- `pyver.py`: exact CPython version checks.
- `bytecode.py`: raw code object decoding.
- `opcodes.py`: 3.14.5 opcode specs and normalization.
- `exception_table.py`: parser and table model.
- `bytecode_cfg.py`: block discovery and CFG edges.
- `hir.py`: HIR data model.
- `lower.py`: bytecode CFG to HIR lowering.
- `verify.py`: verifier passes.
- `qbe.py`: QBE IL model and renderer.
- `dumps.py`: stable textual dumps for tests and debugging.

## 18. Implementation Milestones

### Milestone 1: Decoder And Opcode Table

- Assert CPython 3.14.5.
- Decode `co_code` manually.
- Account for inline caches.
- Build initial opcode table.
- Normalize selected superinstructions.
- Add tests against `dis`.

### Milestone 2: Exception Table Parser

- Parse `co_exceptiontable`.
- Test against `dis._parse_exception_table()`.
- Represent protected ranges, handler target, stack depth, and `lasti`.

### Milestone 3: Bytecode CFG

- Identify block starts.
- Build normal successors.
- Split at exception boundaries.
- Attach exceptional successors.
- Add CFG verifier and dumps.

### Milestone 4: Stack-To-HIR Lowering

- Implement frame-state simulation.
- Support straight-line functions.
- Support fast locals and small constants.
- Support binary ops and returns.
- Add HIR verifier.

### Milestone 5: Branches And Loops

- Lower conditional jumps to HIR branches.
- Add block parameters and edge arguments.
- Support if/else.
- Support simple while loops.
- Verify stack/local joins.

### Milestone 6: Represent Application Ops

- Represent `LOAD_GLOBAL`, `LOAD_ATTR`, and calls in HIR.
- Preserve effect and may-raise metadata.
- Reject QBE lowering until helper-call lowering is available.

### Milestone 7: QBE Projection

- Implement QBE IL data model or renderer.
- Lower supported HIR subset.
- Convert block args to QBE phis.
- Emit helper calls for generic Python operations where practical.
- Parse generated IL with QBE when available.

### Milestone 8: Documentation And Diagnostics

- Document supported opcode subset.
- Add unsupported opcode diagnostics with bytecode offset and source position.
- Add example dumps for representative functions.

## 19. Non-Goals For V1

V1 should not attempt:

- native executable memory management;
- PEP 523 integration;
- real deoptimization;
- OSR;
- inlining;
- refcount optimization;
- object unboxing;
- allocation virtualization;
- CPython version portability;
- broad opcode coverage;
- optimized inline caches.

However, v1 data structures must leave room for these features. In particular,
do not design snapshots, effects, or HIR values in a way that assumes one
physical frame always equals one logical Python frame.

## 20. Design Invariants

These invariants should guide implementation:

```text
Exact bytecode invariant:
    Every decoded instruction and jump target corresponds to real CPython
    3.14.5 bytecode offsets.

Block argument invariant:
    Every block declares exactly the values it needs from predecessors, and
    every predecessor terminator supplies exactly those values.

Exception invariant:
    Every block has uniform exception metadata, and may-raise operations know
    their exceptional successor or rejection reason.

Effect invariant:
    No Python-visible effect is reordered or hidden by the IR.

Projection invariant:
    QBE lowering is a checked projection of supported HIR, never a lossy best
    effort.

Future deopt invariant:
    At every guard, call, may-raise op, and safepoint, the IR can eventually
    attach enough state to reconstruct Python frames.
```

## 21. Open Questions After V1

- Should C1 lower generic Python operations through helper calls first, or
  should it immediately use CPython's internal vectorcall and opcode helper
  routines?
- Should the QBE integration use textual IL for a while, or should we quickly
  construct QBE `Fn` objects directly?
- What is the exact ownership model for borrowed values from 3.14 opcodes like
  `LOAD_FAST_BORROW`?
- Which CPython internal version tags and cache invalidation mechanisms should
  become the dependency API?
- How much exception handling should be normal CFG versus cold side exit?
- What is the smallest useful deopt snapshot for CPython 3.14.5?
- How should frame introspection trigger deopt or conservative compilation?

These should not block v1. V1's job is to make bytecode structure, Python frame
state, and QBE projection explicit enough that these questions can be answered
with working code in front of us.
