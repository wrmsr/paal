# Development Log

## 2026-07-09

Checkpoint: amd64 Linux is a first-class native target, the baseline tier now compiles branches (if/else and loops), and
a serious pre-existing refcount leak in the eval-frame hook is fixed.

### amd64 as a first-class target

The baseline pipeline is arch-neutral above the pyqbe target flip (front-end -> recipe -> MIR -> QBE text -> pyqbe ->
pyasm -> `CodeMemory`), so amd64 was always "a flip away". It turned out to already work end-to-end on this x86-64 host
- QBE lowers the `(tstate, frame, cs)` entry to the SysV ABI, pyasm assembles amd64, `CodeMemory` mmaps it - but nothing
exercised it: `test_e2e.py` and the JIT-thread corpus were gated on arm64. Those gates now cover both arches
(`machine in ('arm64', 'amd64')`), and the whole branch/leak test suite below runs on amd64 here. The hand-written
`Arm64Assembler` smoke tests stay arm64-only by nature (they are literal AArch64 bytes, not the compiler path).

### Branches: bytecode -> CFG

The front-end was a single straight-line path; it is now a CFG of basic blocks. `decode()` finds block leaders (entry,
every jump/branch target, the instruction after any block-ender), partitions the real instructions into blocks, and runs
a forward worklist that assigns each block a statically-known operand-stack **entry depth**, failing closed on stack
underflow or a predecessor disagreement. Unreachable blocks are pruned.

The key enabler is eager-localsplus mode: **all** frame state (locals and the operand stack) lives in `frame->localsplus`
memory, so a control-flow join needs no phis or block-arguments - values flow through memory and a block is just a label.
QBE does its own SSA/regalloc over the resulting loads/stores. This is exactly why the "dumb" baseline handles branches
(and, later, exception edges) cheaply: the only cross-block SSA value we emit is the localsplus base pointer, defined in
a synthetic `start` block that dominates everything.

`OpInfo` grew a `control` field - `next` | `return` | `jump` | `branch` - owned by the lowerer, plus `branch_flag` (the
recipe-local 0/1 word a `branch` tests). The lowerer emits one MIR block per CFG block, ending it with the terminator the
final instruction's control dictates: `ret` for return, `jmp` for jump/fallthrough, `jnz branch_flag, taken, fallthrough`
for a branch. may_error leaves still split a fresh continuation block inline.

New opcodes (recipes validated against `bytecodes.c` via pyops as always): `STORE_FAST`, `STORE_FAST_LOAD_FAST`,
`STORE_FAST_STORE_FAST`, `LOAD_FAST_LOAD_FAST`, `TO_BOOL`, `COMPARE_OP`, `POP_JUMP_IF_FALSE`, `POP_JUMP_IF_TRUE`,
`JUMP_FORWARD`, `JUMP_BACKWARD`. New intrinsics: `StoreLocal`, `XClose`, `IsFalse`, `IsTrue`. New `_rt` leaves:
`paal_sr_xclose`, `paal_sr_is_false`, `paal_sr_is_true`, and two that fold an oparg-conditional or `<0`-error shape the
recipe vocabulary can't express - `paal_object_to_bool` (TO_BOOL's `PyObject_IsTrue` + `<0` error, returning the
immortal `Py_True`/`Py_False` or NULL) and `paal_rich_compare` (COMPARE_OP's `RichCompare` + the `oparg & 16` bool
coercion). Both return a `PyObject*` so error detection rides on a genuine NULL - which matters, because under
free-threading `PyStackRef_NULL` is *not* bit-zero (`Py_TAG_DEFERRED`), so only a real `PyObject*` NULL works with the
existing `jnz`-on-result error path.

`RESUME` is still skipped. `JUMP_BACKWARD` runs a real periodic check on every backedge (`paal_check_periodic`, folding
the interpreter's `_CHECK_PERIODIC`): it reports a QSBR quiescent state so free-threaded reclamation progresses in tight
loops, and services the eval breaker via `_Py_HandlePending` when armed. On a pending event (a signal set an exception,
e.g. `KeyboardInterrupt`) the leaf returns NULL and the ordinary error exit unwinds - so **hot jitted loops are
interruptible** (Ctrl-C escapes a native loop; verified out-of-process in `test_hot_loop_is_interruptible`).

Verified natively (amd64): `if/else` over int/str/list/None/float truthiness; `while` summation through 1000 iterations
(COMPARE_OP + POP_JUMP_IF_FALSE + the JUMP_BACKWARD backedge + STORE_FAST_LOAD_FAST); tuple-swap via
STORE_FAST_STORE_FAST/LOAD_FAST_LOAD_FAST; and exceptions raised inside TO_BOOL (`__bool__`) and COMPARE_OP (`__gt__`)
propagating cleanly with the function still healthy afterward.

### The frame-teardown leak

Chasing refcounts on the new branch code surfaced a bug that predates it: the eval-frame hook called the native entry and
returned its result **without tearing the frame down**. The default evaluator, on its RETURN path, clears the frame's
locals and operand stack (decref), decrefs the code object, and pops the frame off the data stack; replacing it means
doing the same. We weren't - so every local, arguments included, leaked (2000 objects created, 0 finalized in the test
that caught it). The fix is one call, `_PyEval_FrameClearAndPop(tstate, frame)`, after the entry returns; the JIT pushes
no sub-frames, so `tstate->current_frame` is already the caller and needs no fixup. This also makes the error-exit
contract real - the lowerer leaves the faulting inputs live on the operand stack precisely so teardown closes them, which
only works now that teardown actually runs. Added a `throwflag == 0` guard so a resume-with-exception never enters native
code. Regression test asserts real finalization (`__del__` count), not just `sys.getrefcount` arithmetic.

### Exception-handling groundwork

Started, not finished. `baseline/exceptiontable.py` parses CPython 3.14's zero-cost `co_exceptiontable` (varint format)
into inspectable entries, validated byte-for-byte against `dis._parse_exception_table`. The front-end now parses it and
refuses handler-bearing code with the precise handler offsets rather than a blanket message - still fail-closed, but
wired in. The design note in that module records why the baseline is well positioned: because every may_error leaf
already exits by returning NULL for CPython's own unwinder, and all state lives in localsplus, "catching" is the same
shape as a branch - route the error exit to the handler block with the operand stack unwound to the table-specified
depth, instead of to the NULL return. Building those exceptional edges into the CFG and lowering handler blocks
(`PUSH_EXC_INFO`, `CHECK_EXC_MATCH`, `RERAISE`, `POP_EXCEPT`) are the next steps.

### State

`make check` (flake8 / ruff ALL / mypy) green; the paal suite is 59 tests, all passing on amd64 Linux 3.14.6t. The
generated `_op_infos.py` now holds 17 ops.

Next targets (named seams, not built): exceptional CFG edges + handler lowering; the operand-stack-evaporation pass
(stack values into SSA temps instead of localsplus); more opcodes via the recipe table; and exercising the arm64 path on
real hardware.
