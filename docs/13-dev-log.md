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

## 2026-07-10

### Planting a flag: generated code calls CPython guts directly

`FORMAT_WITH_SPEC`'s `paal_format` shim did nothing but `return PyObject_Format(value, spec)` - pure ceremony around an
exported CPython symbol. That is the wrong shape for this project. The C[++] runtime exists to do what the Python
*can't* (frame-internals access, the vectorcall dance, refcount-safe close); a passthrough to a public C-API function
isn't that. So: **generated code now calls plain exported CPython symbols directly, by address, with no native shim.**

New module `paal/symbols.py`. `cpython_symbol_addr(name)` resolves an exported symbol via `ctypes.pythonapi` (dlsym on
the running interpreter) and returns its absolute address; `SymbolTable(dict)` wraps the `_rt` helper table and, on a
miss, resolves the name through ctypes and memoizes it. `codegen()` now passes `SymbolTable(_rt.get_helper_addrs())` to
the lowerer, so a `LeafCall`/`LeafCallTable` whose symbol isn't a `paal_*` shim resolves to the CPython export. ctypes
is **never on the generated code's call path** - it is only how the *compiler* (on the JIT thread, at compile time)
finds the symbol, which is then baked in as an immediate. Verified the ctypes-resolved address matches what the C
runtime returned for `&PyObject_Format`, `&_PyEval_BinaryOps`, etc. - exact, as expected for a single process image.

The recognizer's C-leaf table changed from `_LEAF_SHIMS: dict[str, str]` (C-API -> `paal_*` wrapper) to
`_DIRECT_LEAVES: frozenset[str]` (C-API called as-is). A leaf qualifies when it's an exported symbol with an already
straight `(PyObject* ... -> PyObject*)` signature. Widening coverage for such a leaf is now *just adding its name to the
set* - not even a shim. Fail-closed is unchanged: a leaf not in the set is still `Unrecognized`.

Deleted from `helpers.cc`: the `paal_format` / `paal_negative` / `paal_invert` / `paal_get_iter` passthrough shims and
their registrations, plus the raw `_PyEval_BinaryOps` registration (a data symbol - ctypes resolves its base address
identically). The helper table now holds *only* genuine `paal_*` shims. The generated `_op_infos.py` names the CPython
symbols directly (`sym='PyObject_GetIter'`, `table='_PyEval_BinaryOps'`, ...).

This is a tone-setter as much as a cleanup: the pure-Python compiler owns policy, and when it can weave a CPython call
straight into the machine code it does, leaving the native extension for only what genuinely needs C. `paal/symbols.py`
supersedes the "helper table is the sole source of truth" note in `00-...§2.4` for the subset that are plain exported
symbols; project-specific wrappers still live in the table. `test_symbols.py` pins address resolution, the
helper-table-then-ctypes precedence, fail-closed on a missing symbol, and that the four shims are gone from the
runtime. 103 tests green; an end-to-end `summarize()` runs natively with its GET_ITER / BINARY_OP / UNARY_NEGATIVE /
FORMAT_WITH_SPEC leaves all dispatched straight to CPython.

### Retiring the predicate-family shims (the planned "v3", but via direct calls, not C-shim synthesis)

The plan's v2 (retire LOAD_GLOBAL/LOAD_ATTR by recognizing a conditional-null push) and v3 (retire the
TO_BOOL/COMPARE_OP/IS_OP/CONTAINS_OP shims by *synthesizing* C shims) both dissolved on contact with the actual DSL:

- **v2 is a dead end.** LOAD_GLOBAL/LOAD_ATTR are not "value + conditional null" - their *value production* is bespoke:
  `_LOAD_GLOBAL` uses `GLOBALS()`/`BUILTINS()`/`GETITEM(FRAME_CO_NAMES,…)` and `_PyEval_LoadGlobalStackRef` (a stackref
  **out-param** write); `_LOAD_ATTR` is an `if(oparg&1)` split whose method arm calls `_Py_LoadAttr_StackRefSteal`
  (another out-param helper). Our hand-authored recipes are deliberate *simplifications*, not transcriptions. They stay
  overrides - correctly bespoke.
- **v3 became unnecessary.** The predicate shims only fold an `int`-returning call + `<0` error + `Py_True/Py_False`
  materialization. But `PyObject_IsTrue`, `PySequence_Contains`, `PyObject_RichCompare` are all exported - so the
  direct-call flag lets the generated code call them straight, and a little new IR does the bool part. No generated C.

New IR (`opinfo/intrinsics.py`): `LeafCallInt` (a C-int leaf whose error sentinel is `result < 0`, distinct from
LeafCall's NULL), `BoolFromInt` (materialize the interned bool from a 0/1 flag ± a compile-time oparg negate bit), and
`Identity` (pointer equality, since `Py_Is` is a macro not a symbol). These needed a comparison primitive the minimal
MIR lacked, so `mir` gained `Cmp` - a QBE compare node (`cnew`/`ceqw`/`ceql`/`csltw`, operand width in the mnemonic,
0/1 result in `ty`); it renders exactly like a `Bin`, so no backend change. `BoolFromInt` lowers with **no branch**: it
normalizes the flag to a clean `l` 0/1 (a set negate bit turns `!= 0` into `== 0`), then picks the singleton address
arithmetically (`id(False) + flag*(id(True)-id(False))`) and wraps it with `paal_sr_new` (immortal-safe).

The recognizer learned the idioms: `int x = <fn>(...)` → LeafCallInt, `ERROR_IF(x < 0)` → its int-error, the
`... ? PyStackRef_True : PyStackRef_False` ternary → BoolFromInt, `Py_Is(...)` → Identity, and a trailing/embedded
`^ oparg` negate bit (folded into the bool). **TO_BOOL, CONTAINS_OP, IS_OP are now recognizer-derived** and their
overrides are gone. **COMPARE_OP** keeps an override but a one-line one: a `CompareOp` marker whose bespoke lowering
(like CALL/BUILD_*) calls `PyObject_RichCompare` / `PyObject_IsTrue` / `Py_DecRef` directly and resolves the `oparg&16`
cast at *compile time* (emitting only the taken arm - the runtime branch the shim did is gone). Both COMPARE_OP arms
are tested: the non-coerce form returns the raw `__lt__` result, the coerce form bool-casts it.

Deleted from `helpers.cc`: `paal_object_to_bool`, `paal_is`, `paal_contains`, `paal_rich_compare`. Nine
raw-CPython-or-passthrough symbols have now left the C runtime this session; 29 genuine `paal_*` shims remain (stackref
tagging, frame internals, the vectorcall/build/global/attr paths - things Python genuinely can't do inline). 107 tests
green (`test_symbols`, `test_recognizer` predicate assertions, a two-arm COMPARE_OP + TO_BOOL native test, a `Cmp`
MIR render+exec test); `make check` clean. The predicate family now runs with zero per-op C - `PyObject_IsTrue`,
`PySequence_Contains`, `PyObject_RichCompare`, and pointer-`is` all dispatched from JIT-emitted machine code.

Still bespoke (correctly): CALL, BUILD_*, FOR_ITER, RETURN_VALUE, the jumps, LOAD_GLOBAL/LOAD_ATTR (frame-internals +
stackref out-params), LOAD_SMALL_INT (immortal array), UNARY_NOT (bool flip). Next natural steps: the comprehension ops
(`LIST_APPEND`/`SET_ADD`/`MAP_ADD`) need oparg-deep stack addressing; LOAD_GLOBAL/LOAD_ATTR could get *thinner* shims
now that the generated code can call `_PyEval_LoadGlobalStackRef` / `_Py_LoadAttr_StackRefSteal` directly.

### Oparg-deep stack addressing (SWAP / COPY, and the comprehension ops wired)

Until now the generic lowering only addressed a fixed handful of top-of-stack slots and *rejected* any oparg-sized
(`unused[oparg-1]`) window - so a recipe couldn't reach a value below one. The fix is small and general: `_instr`'s
input/output walk now steps over each slot by its **evaluated extent** (`_slot_extent`) instead of a fixed 1 - a size-1
slot is loaded/stored, a size-0 conditional binds nothing, and a size-N window is a pass-through we only step past. That
step is exactly what lands the slot on the *far* side of the window (a container the recipe peeks, a value it dups) at
its correct oparg-deep localsplus index. `eval_size` grew `oparg-1`/`oparg-2`; `_gen` stopped adding a pass-through
window (an output whose name is also a sized input) to `refuse_when_present`.

That unlocked, as ordinary fixed-slot recipes:

- **COPY(oparg)** = `Dup(bottom -> top)`; the generic store places `top` oparg-deep. **SWAP(oparg)** = a `SwapOp`
  marker whose bespoke lowering swaps two localsplus slots in place (pure relabeling - no refcount, no Python). Both are
  `pure`, appear in ordinary code, and are tested end-to-end via `lst[i] += 1` (which emits `COPY 2`, `SWAP 3`,
  `SWAP 2`) and chained assignment (`COPY 1`).
- **LIST_APPEND / SET_ADD / MAP_ADD**: the container is peeked at the *bottom* of the `unused[oparg-1]` window with the
  value(s) on top - the motivating oparg-deep case. Recipes call `PyList_Append` / `PySet_Add` / `PyDict_SetItem`
  directly (the DSL's `_PyList_AppendTakeRef` is a non-exported header inline; the exported borrow-variants are the
  refcount-equivalent, all returning `0/-1` so the existing `<0` LeafCallInt error applies). No shims.

The comprehension ops are correct-by-construction on the now-tested machinery (oparg-deep walk + LeafCallInt) but are
**not reachable end-to-end yet**: an inlined comprehension's bytecode carries an exception table plus
`LOAD_FAST_AND_CLEAR` / `RERAISE` (the hidden-variable save/restore), and the front-end refuses code with an exception
table. So they're pinned by a synthetic-`DecodedCode` smoke test (they lower to valid, relocation-free machine code,
including a deep oparg=5 window) and table-shape assertions, not live execution. Reaching them is the exception-handling
milestone - the long-planned groundwork - which also unblocks `try`/`except`. 42 ops in the table; 110 tests green;
`make check` clean.
