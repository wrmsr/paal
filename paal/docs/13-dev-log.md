# Development Log

## 2026-07-09

Checkpoint: the recipe **auto-recognizer** (v1) is live. Straight-line opcode recipes are now *derived* from the pyops
uop body instead of hand-authored, and adding a new op of a known shape needs only a C shim - the recipe comes free.

### Why

Every recent op was the same motion: a small C shim (sometimes) plus a hand-authored `Recipe` that mechanically
transcribes the `bytecodes.c` micro-op body into our intrinsic vocabulary. At 36 ops with a long tail ahead, that
transcription was the bottleneck - and increasingly rote. The recognizer automates it.

### The shape

`paal/opinfo/recognizer.py` is a token-pattern transpiler over the uop's statement AST - deliberately **not** a C
compiler. pyops parses each uop into a statement tree (`SimpleStmt`/`IfStmt`/`MacroIfStmt`/...) but leaves expressions
as flat token lists, so the recognizer walks statements and matches the stereotyped DSL idioms in those token runs,
leaning on pyops' pre-computed facts (the stack effect; `find_escaping_api_calls`; the error-mode properties). It emits
the matching intrinsics and, crucially, is **fail-closed**: any statement or shape it doesn't positively recognize
returns `Unrecognized`, and the caller falls back to a hand-authored override. The tier's "refuse, never miscompile"
invariant moves up into codegen unchanged.

v1 recognizes the direct idioms: `GETLOCAL`/`GETLOCAL=` (load/store-local), the `PyStackRef_*`
dup/borrow/new/steal/as-object/close/xclose wrappers, `PyStackRef_NULL`, the `GETITEM(FRAME_CO_CONSTS, oparg)`
frame-const, and leaf / indexed-table calls whose NULL result feeds an `ERROR_IF`/`if (x == NULL) ERROR_NO_POP`. It
handles the real-world wrinkles the token dump surfaced: declaration-assignments (`_PyStackRef tmp = ...`), **nested
calls** (`PyObject_GetIter(PyStackRef_AsPyObjectBorrow(x))` hoists the inner borrow to its own intrinsic), oparg-temp
bindings (`oparg1 = oparg >> 4`), and picking the single semantic uop past `_SPECIALIZE_*` noise. Dropped
`MacroIfStmt` blocks (specialization/stats/`#ifdef`) are checked to not touch stack state before being ignored.

### Where it slots in

`_gen.SUPPORTED` lists every compiled op in table order. For each, `_gen` uses the hand-authored override in
`recipes.py` (`RECIPES`) if present, else calls `recognize(semantic_uop(...))`; a supported op that is neither
overridden nor recognized fails the build loudly. Everything still flows through the unchanged `_build_one` validation
into the checked-in `_op_infos.py`.

### The migration

16 straight-line recipes were deleted from `recipes.py` (which shrank from 36 to 20 entries) and are now
recognizer-derived: `LOAD_FAST[_BORROW][_LOAD_FAST...]`, `LOAD_CONST`, `STORE_FAST[_LOAD_FAST/_STORE_FAST]`,
`BINARY_OP`, `UNARY_NEGATIVE/INVERT`, `POP_TOP`, `GET_ITER`, `END_FOR`, `POP_ITER`, `PUSH_NULL`. The remaining 20
overrides are exactly the shapes the recognizer defers on: bespoke variable-arity / control-flow (`CALL`, `FOR_ITER`,
`BUILD_*`, jumps, `RETURN_VALUE`), oparg-conditional pushes (`LOAD_GLOBAL`, `LOAD_ATTR`), the int-error +
bool-materialization shim-fold family (`TO_BOOL`, `COMPARE_OP`, `IS_OP`, `CONTAINS_OP`, `UNARY_NOT`), and
`LOAD_SMALL_INT`'s immortal-array load. The recognizer defers on all 20 with sensible reasons and zero crashes.

Behavior preservation is proven the right way: the recognizer emits intrinsics in its own canonical order (so
`_op_infos.py` reorders some entries - `Close` after `Steal`, fresh temp names), but all 90 pre-existing native/e2e
tests still pass - they *execute* every op shape. A shim-signature mismatch the migration surfaced (`paal_get_iter`
carried a phantom `tstate` the DSL call doesn't pass) was fixed by aligning the shim to the DSL call - the recognizer
translates a leaf call's args directly, so shim signatures must mirror the DSL.

### The payoff, demonstrated

`FORMAT_WITH_SPEC` (f-string format specs, `f"{x:5}"`) was added with **no recipe** - a three-line `paal_format` shim,
one `_LEAF_SHIMS` entry, one `SUPPORTED` entry - and the recognizer derived the recipe. `f"{x:5}"` compiles and runs
natively (`42 -> "   42"`). That is the whole point: for an op of a known shape, coverage is now shim-only.

### State

`make check` green; the paal suite is 99 tests on amd64 Linux 3.14.6t. 37 ops in the generated table.
`test_recognizer.py` pins the recognizer (exact derivations for LOAD_FAST/BINARY_OP/GET_ITER, deferral with the right
reason on the 20 override shapes, determinism, semantic-uop selection).

Next (deferred per the v1 scope): **v2** - recognize `if (oparg & 1) { out = PyStackRef_NULL; }` to retire the
LOAD_GLOBAL/LOAD_ATTR overrides; **v3** - synthesize the C shim for the `int err; ERROR_IF(err<0); res = err ? True :
False` family, closing TO_BOOL/COMPARE_OP/IS_OP/CONTAINS_OP and the predicate tail. Then oparg-deep stack addressing
unlocks the comprehension ops (`LIST_APPEND`/`SET_ADD`/`MAP_ADD`).
