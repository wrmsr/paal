# Initial Bytecode/HIR/QBE Slice

## Summary

The first implementation slice establishes the v1 pipeline skeleton described in
`docs/00_Bytecode_To_Qbe_Plan.md`:

```text
CPython 3.14.5 code object
    -> manual bytecode decoder
    -> exception table parser
    -> bytecode CFG
    -> Python-aware HIR
    -> conservative QBE IL projection
```

This is not executable JIT code yet. The goal of this slice is to make bytecode
structure, frame state, block joins, and the QBE target shape explicit and
testable. The code is intentionally fail-closed: unsupported opcodes,
specialized bytecode, inconsistent stack states, unsupported HIR operations, and
invalid QBE projections raise explicit exceptions.

## Implemented Modules

The package now has small, focused modules:

- `pyssa/pyver.py` checks that the runtime is exactly CPython 3.14.5.
- `pyssa/errors.py` defines explicit compiler exception types.
- `pyssa/opcodes.py` centralizes opcode sets, cache metadata, jump categories,
  supported opcode declarations, and packed local-pair decoding.
- `pyssa/bytecode.py` decodes `code.co_code` directly, preserving CPython bytecode
  offsets and accounting for inline caches.
- `pyssa/exceptiontable.py` parses `co_exceptiontable` using the CPython 3.14
  varint format.
- `pyssa/bytecodecfg.py` builds block boundaries and normal/exception successor
  edges.
- `pyssa/hir.py` defines the first HIR data model.
- `pyssa/lowering.py` performs stack/local abstract-state analysis and lowers
  bytecode blocks to HIR.
- `pyssa/verification.py` verifies bytecode, CFG, and HIR consistency.
- `pyssa/qbe.py` renders a conservative textual QBE IL projection for the
  supported HIR subset.
- `pyssa/dumps.py` provides stable bytecode, CFG, and HIR dumps for tests and
  debugging.
- `pyssa/compilation.py` exposes the current high-level `compile_code()` API.

The module names follow the repository codestyle rule against underscores in
non-test module names.

## Bytecode Decoding

The decoder reads `co_code` manually rather than using `dis.get_instructions()`
as the implementation. It uses CPython's opcode metadata for names and inline
cache sizes, then verifies that the byte stream has the expected `CACHE` entries
after cache-bearing instructions.

Important 3.14.5 details now encoded:

- Bytecode offsets remain the source of truth.
- Inline caches consume bytecode address space.
- Relative jump arguments are measured from the offset after inline caches.
- `EXTENDED_ARG` is decoded so later wide operands can be represented.
- Specialized opcodes exposed through `opcode._specialized_opmap` are rejected.
- Packed local superinstructions use high-nibble/low-nibble local indexes.
- `COMPARE_OP` operands carry both comparison identity and a boolean-result flag.

The decoder currently supports enough argument resolution for constants, small
ints, locals, packed local pairs, globals, attributes, binary operations,
comparisons, and jumps.

## Exception Tables

`co_exceptiontable` parsing is implemented independently. Tests compare it to
`dis._parse_exception_table()` as an oracle, but production code does not depend
on that private helper.

The CFG builder uses exception entries to split protected ranges and attach
exceptional successors. HIR lowering still rejects unreachable handler-only
blocks, which is intentional for this slice. The important point is that the CFG
can already see the exceptional shape instead of pretending Python exception
control flow does not exist.

## CFG Construction

The CFG builder creates block starts from:

- offset zero;
- jump targets;
- instruction offsets after terminators;
- exception handler targets;
- exception protected-range boundaries.

Each block records:

- bytecode offset range;
- contained decoded instructions;
- normal successors;
- exceptional successors;
- uniform exception metadata.

The verifier checks that successors resolve and predecessor lists agree.

## HIR Lowering

HIR lowering is split into two pieces.

First, an abstract-state pass computes entry stack heights and fast-local
boundness for every normally reachable block. This avoids retroactively patching
block parameters when loops or joins are discovered. Local status is one of:

```text
UNBOUND
BOUND
MAYBE
```

Second, the HIR builder creates block parameters from that abstract state and
simulates the Python operand stack and fast locals with actual HIR values.

Currently represented HIR operations include:

- constants and small ints;
- local loads and stores;
- stack manipulation;
- generic unary, binary, comparison, truthiness, and identity operations;
- globals, attributes, and calls as effectful Python operations;
- branches, jumps, and returns.

Generic Python operations are marked `may_raise` where appropriate. The slice
does not yet model full exception edges per operation in HIR, but it preserves
the metadata needed to make that transition.

## Block Arguments

The HIR uses block arguments. For v1 simplicity, non-entry blocks receive
parameters for all live stack slots and all locals that the abstract-state pass
knows are bound or maybe bound at the block entry.

This deliberately over-passes locals. For example, branch body blocks may receive
the original function argument even if the block body does not read it. This is
acceptable for the first slice because it makes edge-state transfer explicit and
keeps the lowering algorithm simple. Later live-in analysis can shrink block
parameter lists.

## QBE Projection

The QBE renderer lowers a restricted HIR subset:

- `PyObject*` values become QBE `l`;
- boolean values become QBE `w`;
- HIR block params become QBE `phi` instructions;
- generic binary and comparison operations become helper calls;
- truthiness and boolean negation become helper calls or QBE comparisons;
- returns become `ret` of an `l` value;
- branches become `jnz`.

The QBE projection intentionally rejects:

- globals;
- attributes;
- calls;
- maybe-unbound local checks;
- null and unbound sentinel values escaping into QBE.

This lets straight-line arithmetic and simple loops render to valid-looking QBE
IL while refusing to hide complex Python semantics inside an accidental lowering.

## Tests

The initial pytest coverage uses real CPython functions as fixtures. It checks:

- inline-cache-aware bytecode decoding;
- exception table parsing against `dis`;
- branch and loop CFG construction;
- straight-line and loop HIR lowering;
- call/global representation in HIR;
- QBE rejection for represented-but-unsupported application operations;
- QBE rendering for the supported loop subset;
- fail-closed behavior for unsupported opcodes.

Validation commands run for this slice:

```text
make check
make test
```

Both pass at the time this document was written.

## Current Limitations

The largest intentional limitations are:

- Exception handlers are visible in CFG but not yet lowerable to HIR.
- HIR may-raise operations do not yet carry explicit exceptional edge arguments.
- Fast-local live-in precision is coarse.
- QBE output is a textual projection, not direct QBE in-memory construction.
- QBE helper functions are external placeholders.
- Globals, attributes, and calls are HIR-only for now.
- Refcount ownership is not modeled yet.
- Deopt snapshots are not implemented yet.

These are design boundaries, not silent gaps. The code raises rather than
guessing when a requested stage encounters one of these unsupported areas.

## Next Work

The next useful slice is to broaden the bytecode and HIR subset without weakening
the fail-closed posture:

- add focused tests for more stack manipulation and local superinstructions;
- improve exception CFG diagnostics and optionally allow HIR functions that
  contain handler-only blocks as explicit unsupported blocks;
- add more precise local live-in computation to reduce block params;
- decide how generic helper-call QBE lowering should represent globals,
  attributes, and calls;
- add a small QBE parser smoke test when the `qbe` binary is available.
