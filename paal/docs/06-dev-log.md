# Development Log

## 2026-06-09

Checkpoint: the baseline ("C1") tier is live on Linux arm64 — the hardcoded add/const-return PoC is retired and the JIT
now compiles supported code objects generally, through our own IR, per the plan in
[05-baseline-tier-plan.md](05-baseline-tier-plan.md).

Pipeline (all but the OpInfo table runs at compile time):

- `paal/mir/`: a type-based (Java-style) node hierarchy mirroring the slice of QBE the baseline needs, with a builder
  and a renderer to QBE IL text. `backend.assemble()` drives the existing pyqbe stack in-process and assembles its
  output with pyasm's text frontend, yielding one self-contained `.text` (no relocations — every call goes through a
  compile-time-constant address, materialized by QBE as `mov`+`movk`/`blr`).
- `paal/opinfo/`: the opcode-semantics IR. A small primitive intrinsic vocabulary (`LoadLocal`, the `_PyStackRef` ops,
  `LeafCall`/`LeafCallTable`) and a frozen `OpInfo`. Hand-authored recipes for the handful are merged with stack
  effects/properties pulled from `pyops` (a read-only oracle over `bytecodes.c`), validated against the DSL, and
  codegen'd (`make gen-opinfo`) into a single declarative `OP_INFOS` table (`_op_infos.py`, checked in). Sub-views are
  derived from that one list at import.
- `paal/baseline/frontend.py`: canonical-bytecode decode, `EXTENDED_ARG` folding, fail-closed refusal (instrumented or
  traced code, exception tables, unsupported ops), and static stack-depth abstract interp over the straight-line handful.
- `paal/baseline/lowering.py`: recipe → MIR in eager-localsplus mode. The JIT owns the operand stack (MIR loads/stores
  against `frame->localsplus`) and the control flow; it calls `_rt` shims for the `_PyStackRef` primitives and
  indirect-calls runtime leaves (`_PyEval_BinaryOps[oparg]`). GC safety (PEP 703) via `frame->stackpointer` syncs before
  Python-running calls and at instruction boundaries.
- `paal/baseline/tier.py`: `BaselineCompiler`, the runtime's default compiler.
- `_rt`: a fixed set of shared shims (`paal_sr_*`, `paal_localsplus`, `paal_set_stacktop`, `paal_frame_const`,
  `paal_small_int`) plus the `_PyEval_BinaryOps` address, all via `get_helper_addrs`.

Supported ops are exactly the add-two-numbers/const-return handful: `LOAD_FAST[_BORROW][_LOAD_FAST_BORROW]`,
`LOAD_CONST`, `LOAD_SMALL_INT`, `BINARY_OP` (generic, any operator), `RETURN_VALUE`; `RESUME` is skipped. The tier is
general (not a hardcoded sequence), and arch lives entirely in the MIR backend (the pyqbe target) — there is no per-arch
lowering code, so amd64 is a target flip. Verified: `a+b` (ints and strings), `a+5`, and const-return JIT-compile and
execute natively through the eval-frame hook.

Retired the whole old hardcoded path: `paal/arch/*lowering.py`, the bytecode planner (`bytecode.py`), and
`CodeCompiler`/`CodeLowerer`. `paal/compiler.py` is now just the compile-result vocabulary.

Next targets (named seams, not built): the operand-stack-evaporation pass (stack values into SSA temps instead of
localsplus); branches/CFG and block-boundary stack agreement; more opcodes via the recipe table; a recognizer that
derives recipes from the DSL body AST; and exercising the amd64 target.
