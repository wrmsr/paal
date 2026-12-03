# 100. CPython 3.15.2t Upgrade (Working Doc)

- **Target:** Free-threaded CPython **3.15.2t** (upgrading from **3.14.10t**).
- **Reference tree:** `/work/cpy315` (checked out at tag `v3.15.2`, with `v3.14.10` fetched for exact diffs).
- **Status:** Research and planning complete; implementation not yet started.

This is a multi-session working document. Part 1 records detailed findings from diffing CPython `v3.14.10..v3.15.2`
against `paal` at HEAD (`3e89951`). Part 2 lays out a mechanism-level upgrade plan. Part 3 catalogs every chunk of
mirrored CPython internal machinery in `paal` for mandatory side-by-side, line-by-line C verification during
implementation. Parts 4 and 5 will accumulate snags and the retrospective as the upgrade proceeds.

---

## Part 1: Findings

### 1. Bytecode and Stack Protocol Changes

#### 1.1 Virtual Iterators (2-Slot Iterator Protocol — Largest Bytecode Change)

CPython 3.15 replaces single-slot stack iterators with a 2-slot `(iter, index_or_null)` protocol on the operand stack so
built-in sequences iterate without allocating a `PyListIterObject` / `PyTupleIterObject` / `PyUnicodeIterObject` /
`PyBytesIterObject` on the heap:

- **`GET_ITER` (stack effect `0 -> +1`, inline cache `0 -> 1`, gained oparg)**:
  - Stack effect is now `(iterable -- iter, index_or_null)`.
  - **Replaces `GET_YIELD_FROM_ITER`** (which is **removed**). The new `GET_ITER` oparg encodes the mode:
    - `0`: normal `for` / iterator acquisition (`GET_ITER_NORMAL`)
    - `1`: `GET_ITER_YIELD_FROM`
    - `2`: `GET_ITER_YIELD_FROM_NO_CHECK`
    - `3`: `GET_ITER_YIELD_FROM_CORO_CHECK`
  - Types implementing the new `PyTypeObject._tp_iteritem` slot (`list`, `tuple`, `str`, `bytes`) leave the container on
    the stack and push `PyStackRef_TagInt(0)` as the second slot (zero heap allocation).
  - Self-iterators (`tp_iter == PyObject_SelfIter`) and general iterators (`PyObject_GetIter`) push `(iter,
    PyStackRef_NULL)`.
  - New specializations: `GET_ITER_VIRTUAL` (`tp->_tp_iteritem != NULL`) and `GET_ITER_SELF`.
  - In `async def`, `GET_AWAITABLE` is now followed by `PUSH_NULL` to supply the second slot before `SEND`.
- **`FOR_ITER` / `INSTRUMENTED_FOR_ITER` / `FOR_ITER_*` (stack effect unchanged `+1`, but consumes 2 slots underneath)**:
  - Effect is `(iter, null_or_index -- iter, null_or_index, next)` (on exhaustion jumps past `END_FOR` leaving
    `(iter, null_or_index)` on stack, followed by `POP_ITER` or `END_FOR` + `POP_ITER`).
  - **`FOR_ITER_LIST` and `FOR_ITER_TUPLE` now operate directly on `(list, tagged_int)` and `(tuple, tagged_int)`**,
    NOT on `PyListIterObject` / `PyTupleIterObject`.
  - `FOR_ITER_RANGE` still uses `(PyRangeIterObject, PyStackRef_NULL)`; `FOR_ITER_GEN` uses `(PyGenObject,
    PyStackRef_NULL)`.
  - New specialization `FOR_ITER_VIRTUAL` invokes `tp->_tp_iteritem` for `str`, `bytes`, etc.
- **`POP_ITER` / `INSTRUMENTED_POP_ITER` (stack effect `-1 -> -2`)**:
  - No longer `macro(POP_ITER) = POP_TOP`. Now `inst(POP_ITER, (iter, index_or_null --))`, popping both slots.
- **`SEND` / `SEND_GEN` / `END_SEND` / `CLEANUP_THROW`**:
  - `SEND` operates on `(receiver, null_or_index, v -- receiver, null_or_index, retval)` and adds two specializations:
    `SEND_VIRTUAL` and `SEND_ASYNC_GEN`.
  - `END_SEND` / `INSTRUMENTED_END_SEND` stack effect changed `-1 -> -2`: `(receiver, index_or_null, value -- val)`.
  - `CLEANUP_THROW` changed `(sub_iter, last_sent_val, exc_value -- none, value)` to
    `(sub_iter, null_in, last_sent_val, exc_value -- none, null_out, value)` (4->3 instead of 3->2).

**Impact on `paal`:**
- Bytecode decoding, `opinfo` recipes, HIR lifting (virtual operand stack depth, exception handler target depths,
  `GET_ITER` / `FOR_ITER` / `POP_ITER` / `END_FOR` / `SEND` / `END_SEND` / `CLEANUP_THROW`, removing
  `GET_YIELD_FROM_ITER`), loop/generator/frameless lowering, and `rote` uops must all adopt the 2-slot iterator stack
  convention.
- **Silver lining for escape analysis (`VirtualSeqIter`)**: On deopt out of a virtualized `list`/`tuple` loop, `paal`
  no longer has to allocate a `PyListIterObject` / `PyTupleIterObject` to materialize the interpreter stack — it can
  simply push `(seq, PyStackRef_TagInt(idx))` directly onto the frame stack! (Wait: verify exact `list`/`tuple`
  exhaustion boundary index semantics against `FOR_ITER_LIST`/`FOR_ITER_TUPLE` when implementing.)

#### 1.2 `RESUME` Inline Cache Word and `<genexpr>` Prologue Shift

- **`RESUME` gained 1 inline cache word (`0 -> 1`)**: `INSTRUCTION_SIZE` is now 2 code units (4 bytes), not 1.
  - `RESUME_OPARG_LOCATION_MASK` changed `0x3 -> 0x7`; `RESUME_OPARG_DEPTH1_MASK` changed `0x4 -> 0x8`.
  - Added `RESUME_AT_GEN_EXPR_START = 4`.
  - `RESUME` family now includes `RESUME_CHECK` and `RESUME_CHECK_JIT`.
- **`<genexpr>` code objects no longer start with `RETURN_GENERATOR` at offset 0!**
  - Disassembly of `(x for x in xs)` in 3.15.2:
    ```text
    0  RESUME            4 (at gen expr start)   # + 1 CACHE word (offset 1)
    2  LOAD_FAST         0 (.0)
    4  GET_ITER          0                       # + 1 CACHE word (offset 5)
    6  RETURN_GENERATOR
    7  POP_TOP
    8  RESUME            0 (at func start)       # + 1 CACHE word (offset 9)
    ```
  - This ensures `iter(xs)` runs eagerly inside the generator expression's call (as required by Python semantics) while
    letting the outer caller pass `xs` directly instead of calling `GET_ITER` before calling the genexpr!
- **Impact on `paal`**:
  - `paal/_rt/eval.cc` (`paal_rt_make_generator`) currently checks `_PyCode_CODE(code)[0].op.code == RETURN_GENERATOR`.
    That check **breaks on every generator expression in 3.15.2**!
  - Generator entry detection, generator creation, `RESUME` instruction skipping/offset math, and compiled-entry
    dispatch must handle both `RESUME`'s cache word and the `<genexpr>` pre-`RETURN_GENERATOR` prologue.

#### 1.3 `LOAD_COMMON_CONSTANT` Expanded (`5 -> 12`) and Used Everywhere for `None`

`Include/internal/pycore_opcode_utils.h` expands `_Py_COMMON_CONSTANTS` from 5 entries to 12:

| Index | 3.14.10 | 3.15.2 |
| --- | --- | --- |
| 0–4 | `AssertionError`, `NotImplementedError`, `tuple`, `all`, `any` | unchanged |
| 5 | — | `list` |
| 6 | — | `set` |
| 7 | — | `None` |
| 8 | — | `""` (empty str) |
| 9 | — | `True` |
| 10 | — | `False` |
| 11 | — | `-1` |

CPython 3.15's bytecode compiler now emits `LOAD_COMMON_CONSTANT 7 (None)` everywhere it previously emitted
`LOAD_CONST None` — including implicit `return None` epilogues, `yield from`, `await`, imports, and **frozen dataclass
`__init__` bodies**.

**Impact on `paal`**:
- HIR lifting currently lowers `LOAD_COMMON_CONSTANT` as an opaque `Leaf` — in 3.15 that would turn every `return
  None`, `True`, `False`, `""`, `-1`, `list`, `set` into an opaque leaf instead of a compile-time `Const`! `lifter.py`
  must lift all 12 `LOAD_COMMON_CONSTANT` entries directly to `Const(obj=...)`.
- `paal/sites/records.py` pattern-matches frozen dataclass `__init__` bytecode; it must recognize `LOAD_COMMON_CONSTANT 7`
  alongside `LOAD_CONST None`.

#### 1.4 Other Opcode, Cache, and Oparg Changes

- **`CALL_FUNCTION_EX` gained 1 inline cache word (`0 -> 1`)**: New specializations `CALL_EX_PY` and
  `CALL_EX_NON_PY_GENERAL`.
- **`IMPORT_NAME` oparg encoding changed**:
  - Was: `co_names[oparg]`.
  - Now: `co_names[oparg >> 2]`, with `oparg & 0x01` = explicit `lazy` keyword (`_PyImport_LAZY_FLAG`) and
    `oparg & 0x02` = cannot-be-lazy / eager (`_PyImport_EAGER_FLAG`).
- **Opcode set diff (`v3.14.10 -> v3.15.2`)**:
  - Removed base opcodes (1): `GET_YIELD_FROM_ITER`.
  - Added base opcodes (1): `TRACE_RECORD` (opcode 255, Tier-2 tracing).
  - Removed specialized opcodes (2): `LOAD_CONST_IMMORTAL`, `LOAD_CONST_MORTAL` (3.15 dropped `LOAD_CONST`
    specialization).
  - Added specialized opcodes (9): `BINARY_OP_SUBSCR_USTR_INT` (ASCII char read from any `str`, not just compact ASCII),
    `CALL_EX_NON_PY_GENERAL`, `CALL_EX_PY`, `FOR_ITER_VIRTUAL`, `GET_ITER_SELF`, `GET_ITER_VIRTUAL`, `RESUME_CHECK_JIT`,
    `SEND_ASYNC_GEN`, `SEND_VIRTUAL`.
  - 196 existing opcodes were renumbered.
- **PEP 798 (Unpacking in Comprehensions)**: Adds **zero** new opcodes — compiles down to existing `LIST_EXTEND`,
  `SET_UPDATE`, `DICT_UPDATE`, and nested `GET_ITER` / `FOR_ITER` loops.

#### 1.5 `Tools/cases_generator` and `Python/bytecodes.c` DSL Restructuring

- **Parser/DSL changes (`Tools/cases_generator/parsing.py`)**:
  - Removed `StackEffect.type` (`:type` annotations on stack effects).
  - Added `replicate(start:stop)` range syntax (in addition to `replicate(n)`).
  - Added new instruction/uop annotations: `no_save_ip`, `replaced`, `specializing`, `register`.
  - Added `record_function_generator.py` and `_RECORD_*` uops inside `bytecodes.c` macros for Tier-2 trace recording.
- **Macro uop factoring (MAJOR impact on `paal/rote` and `paal/pyops`)**:
  - Almost every specialized macro in `Python/bytecodes.c` moved `PyStackRef_CLOSE` out of the body uop into trailing
    `POP_TOP` uops! Examples:
    - `macro(STORE_FAST) = _SWAP_FAST + POP_TOP;`
    - `macro(UNARY_NEGATIVE) = _UNARY_NEGATIVE + POP_TOP;`
    - `macro(TO_BOOL_LIST) = _GUARD_TOS_LIST + unused/1 + unused/2 + _TO_BOOL_LIST + POP_TOP;`
    - `macro(BINARY_OP_SUBSCR_LIST_INT)` now leaves `(res, ls, ss)` followed by `POP_TOP + POP_TOP`.
    - `macro(LOAD_ATTR_INSTANCE_VALUE)` leaves `(attr, o)` followed by `POP_TOP`.
    - `macro(RETURN_VALUE) = _MAKE_HEAP_SAFE + _RETURN_VALUE;`
    - `macro(YIELD_VALUE) = _MAKE_HEAP_SAFE + _YIELD_VALUE;`
  - `_BINARY_OP_INPLACE_ADD_UNICODE` stack effect changed `(left, right --)` to `(left, right -- res)`.
  - `_GUARD_TYPE_VERSION_AND_LOCK` replaced by `_GUARD_TYPE_VERSION_LOCKED` (plus new `_GUARD_TYPE`,
    `_GUARD_NOS_TYPE_VERSION`, `_GUARD_NOS_DICT_SUBSCRIPT`, `_GUARD_NOS_DICT_STORE_SUBSCRIPT`, `_GUARD_TOS_ANY_DICT`,
    `_GUARD_TOS_FROZENDICT`, `_GUARD_NOS_COMPACT_ASCII`, `_GUARD_NOS_NOT_NULL`, `_GUARD_TOS_IS_NONE`,
    `_GUARD_BINARY_OP_SUBSCR_TUPLE_INT_BOUNDS`, `_GUARD_LOAD_SUPER_ATTR_METHOD`, `_GUARD_3OS_ASYNC_GEN_ASEND`).
- **Impact on `paal/pyops`, `paal/opinfo`, and `paal/rote`**:
  - `paal/pyops/csrc/` must be refreshed from CPython 3.15.2 and `paal/pyops/` parser/analyzer updated for the new DSL
    constructs (`replicate(a:b)`, removed `:type`, new annotations, `_RECORD_*` uops).
  - `paal/opinfo/` hand recipes (~75 entries) and pattern recognizer must be reconciled against the refactored macros.
  - `paal/rote/_pins.py` (96 uop fingerprints) and `paal/rote/uops/` must be updated to match the new uop splits (and
    decide how `rote` treats trailing `POP_TOP` and `_RECORD_*` no-op uops).

---

### 2. Specializing / Profiling Interpreter and Monitoring Changes

#### 2.1 Specialization Enablement and Guard Broadening

- **`ENABLE_SPECIALIZATION` is unconditionally `1`** on free-threaded builds (`ENABLE_SPECIALIZATION_FT` was removed).
- **`_PyInterpreterState_SetEvalFrameAllowSpecialization` (`Python/pystate.c`)**: New flag
  `interp->eval_frame_allow_specialization` allowing a PEP 523 eval-frame hook to opt into interpreter specialization
  (`_PyInterpreterState_IsSpecializationEnabled`). For `paal`'s hooked mode we should keep this `0` (the default when an
  eval-frame hook is installed) so `ceval` does not bypass `paal_eval_frame` on specialized Python-to-Python calls.
  Hookless mode (`paal/hookless.py`) continues to get full CPython specialization automatically.
- **Broader guard semantics on specialized dict ops (IMPORTANT for `hints.py` and `rote`)**:
  - `BINARY_OP_SUBSCR_DICT` uses `_GUARD_NOS_DICT_SUBSCRIPT`, checking
    `Py_TYPE(o)->tp_as_mapping->mp_subscript == _PyDict_Subscript` — matches exact `dict`, exact `frozendict`, **and**
    subclasses of either that don't override `__getitem__` (e.g. `defaultdict`, `Counter`, `OrderedDict`).
  - `STORE_SUBSCR_DICT` uses `_GUARD_NOS_DICT_STORE_SUBSCRIPT`, checking `mp_ass_subscript == _PyDict_StoreSubscript` —
    matches `dict` and non-overriding subclasses.
  - `CONTAINS_OP_DICT` uses `_GUARD_TOS_ANY_DICT`, checking `PyAnyDict_CheckExact(o)` — matches `dict` **or**
    `frozendict`.
  - When `paal/hir/profiling/hints.py` sniffs these opcodes, it can no longer assume the container was necessarily exact
    `dict` (though HIR still emits an exact-type guard so mis-guesses deopt safely, recognizing `frozendict` avoids
    pointless deopts!).
- **`FOR_ITER_LIST` / `FOR_ITER_TUPLE`**: Now mean the iterable directly on stack is a `list`/`tuple` (with tagged int
  index), rather than a `list_iterator`/`tuple_iterator`. `hints.py` should also consume `BINARY_OP_SUBSCR_USTR_INT`,
  `GET_ITER_VIRTUAL`, `GET_ITER_SELF`, `FOR_ITER_VIRTUAL`, `CALL_EX_PY`, `SEND_VIRTUAL`, and `SEND_ASYNC_GEN` where
  useful.
- **`_PyBinaryOpSpecializationDescr` (`pycore_code.h`)**: Gained 4 new fields (`result_type`, `result_unique`,
  `lhs_type`, `rhs_type`). `guard` and `action` offsets are unchanged and `layout.cc` already uses `offsetof`.

#### 2.2 CRITICAL BUG TRAP: `_Py_LocalMonitors` Grew from 11 Bytes to 16 Bytes

In `Include/internal/pycore_instruments.h`:
- `_PY_MONITORING_LOCAL_EVENTS` (11) was **REMOVED**.
- `_Py_LocalMonitors.tools` now has length `_PY_MONITORING_UNGROUPED_EVENTS` (**16**), because exception events
  (`PY_THROW`, `PY_UNWIND`, `RAISE`, `EXCEPTION_HANDLED`, `RERAISE`) can now be enabled/disabled per code object via
  `sys.monitoring.set_local_events`.
- **All four places in `paal` that read `local_monitors` MUST be updated**:
  1. `paal/_rt/eval.cc:139` (`paal_rt_local_monitors_active`): loops to `_PY_MONITORING_LOCAL_EVENTS` (compile error ->
     use `_PY_MONITORING_UNGROUPED_EVENTS`).
  2. `paal/llpy/calls.py:766`: `(load_u64(tools, 0) | load_u64(tools, 3)) != u64(0)` — **silently misses bytes
     11..15!** Must become `(load_u64(tools, 0) | load_u64(tools, 8)) != u64(0)`.
  3. `paal/llpy/runtime.py:1160`: same overlapping `(0, 3)` load -> must become `(0, 8)`.
  4. `paal/hir/lowering/entries.py:335`: `b.or_(b.load(tools), b.load(b.add(tools, 3)))` -> must become offset `8`.

#### 2.3 Tachyon Sampling Profiler Frame Invariants (`last_profiled_frame` / `base_frame`)

CPython 3.15 adds the Tachyon statistical sampling profiler (PEP 799 `profiling.sampling`):
- `PyThreadState` gained `last_profiled_frame` and `last_profiled_frame_seq`; `_PyThreadStateImpl` gained an embedded
  sentinel `_PyInterpreterFrame base_frame` at the bottom of the frame stack.
- Whenever CPython pops or clears a frame (`ceval.c`, `genobject.c`, `bytecodes.c`), it calls
  `_PyThreadState_UpdateLastProfiledFrame(tstate, frame, prev)` (a single pointer compare `if (tstate->last_profiled_frame == frame)` — never taken unless Tachyon is actively sampling).
- `paal`'s frame-pop / frame-unlink paths (`_rt/calls.cc`, `_rt/eval.hh`, `_rt/hir_frames.cc`, and compiled frame-unlink
  code in `hir/lowering/entries.py` / `llpy/calls.py`) should maintain `last_profiled_frame` on frame pop so Tachyon
  never dereferences a freed/reused `paal` frame during profiling.

---

### 3. Lazy Imports (PEP 810) — CPython Mechanics & PAAL Design

This is a critical correctness area: lazy imports are used effectfully (late registration / side effects on first read),
so **point of import MUST be identical under CPython and `paal`**, with **zero premature resolution** and **zero
hot-path overhead** on normal non-lazy globals and module attributes.

#### 3.1 Complete CPython 3.15.2 Mechanics

1. **Placeholder type**: `PyLazyImport_Type` (`types.LazyImportType`, `Include/internal/pycore_lazyimportobject.h`,
   `Objects/lazyimportobject.c`, exported via `PyAPI_DATA`, exact check `PyLazyImport_CheckExact(op)`).
2. **Creation**:
   - `IMPORT_NAME`: when `!(oparg & 0x02)` (not marked eager), calls `_PyEval_LazyImportName(tstate, frame, name,
     fromlist, level, explicit_lazy)` instead of `_PyEval_ImportName`. Inside `_PyEval_LazyImportName`, CPython checks
     `is_lazy_import_module_level()` (`frame->f_globals == frame->f_locals`), `oparg & 1`, global lazy mode
     (`-X lazy_imports=all`, `sys.set_lazy_imports`), `sys.set_lazy_imports_filter`, and module `__lazy_modules__`.
     **Requirement:** `tstate->current_frame` MUST be live and accurate when calling `_PyEval_LazyImportName`!
   - `IMPORT_FROM`: checks `PyLazyImport_CheckExact(from)`; if true, calls `_PyEval_LazyImportFrom` (creates another
     `PyLazyImportObject` without triggering resolution of `from`!) instead of `_PyEval_ImportFrom`.
3. **Reification (Resolution)**:
   - `_PyLazyImport_Reify(tstate, placeholder, name, namespace)`: imports the module/attribute, then atomically swaps the
     placeholder in `namespace` via `_PyDict_ReplaceItemIf(namespace, name, placeholder, value)`.
   - If `namespace` is read-only (e.g. `frozendict`), resolves and returns the object without caching it.
   - Tracks in-progress placeholders in `((_PyThreadStateImpl *)tstate)->lazy_imports` (`PySetObject`) to detect cycles.
4. **All 5 exact read sites where CPython checks `PyLazyImport_CheckExact`**:
   1. `_PyEval_LoadGlobalStackRef` (`Python/ceval.c:3637`) — used by `LOAD_GLOBAL` (and fallback of
      `LOAD_FROM_DICT_OR_GLOBALS`). Note: `_PyDict_LoadGlobalStackRef` now returns `PyObject *namespace` (`globals` or
      `builtins`) so `_PyEval_LoadGlobalStackRef` knows which dict to pass to `_PyLazyImport_Reify`!
   2. `_PyEval_LoadName` (`Python/ceval.c:3703`) — used by `LOAD_NAME`.
   3. `LOAD_FROM_DICT_OR_GLOBALS` (`Python/bytecodes.c:2227`) — after `_PyMapping_GetOptionalItem2(namespace, name,
      &err)`.
   4. `LOAD_FROM_DICT_OR_DEREF` (`Python/bytecodes.c:2413`) — after `_PyMapping_GetOptionalItem2(class_dict, name,
      &err)`.
   5. `_Py_module_getattro_impl` (`Objects/moduleobject.c:1378`, plus `:1320` for lazy `__getattr__`) — resolves a
      `PyLazyImportObject` stored in `mod.__dict__`.
5. **CRITICAL SECOND MECHANISM — Lazy Submodules (`lazy import pkg.sub`)**:
   - When `lazy import pkg.sub` executes, `sub` is **NOT** placed as a `PyLazyImportObject` inside `pkg.__dict__`!
   - Instead, CPython records `(pkg_name, sub_name)` in `interp->imports.lazy_pending_submodules` (guarded by atomic
     flag `interp->imports.has_lazy_submodules`).
   - When `pkg.sub` is later accessed via `module_getattro` (`Objects/moduleobject.c:1355`), `sub` **misses**
     `pkg.__dict__`, which triggers `_PyImport_TryLoadLazySubmodule(tstate, mod, name)` (`Python/import.c:4380`), loads
     `pkg.sub`, binds `pkg.sub` in `pkg.__dict__`, and removes it from pending.
   - **Subtle trap**: A JIT that observes "`sub` is absent from `pkg.__dict__`" at compile time MUST NOT assume `pkg.sub`
     raises `AttributeError`, and MUST NOT elide the `module_getattro` lookup on a cache miss!
6. **Why CPython's specialized `_LOAD_GLOBAL_*` and `_LOAD_ATTR_MODULE` have ZERO hot-path lazy check**:
   - `Python/specialize.c` refuses to specialize (`SPEC_FAIL_ATTR_MODULE_LAZY_VALUE`) whenever the current dict value is
     `PyLazyImport_CheckExact(value)`.
   - CPython registers reserved dict watcher **`MODULE_WATCHER_ID = 2`** (`module_dict_watcher`,
     `Objects/moduleobject.c:204`, attached to every module's `md_dict` and to `globals`/`builtins` during
     `LOAD_GLOBAL` specialization). Whenever `PyDict_EVENT_MODIFIED` stores a `PyLazyImportObject`, the watcher calls
     `_PyDict_ClearKeysVersionLockHeld(dict)`, invalidating every specialized `dk_version` cache.
   - Therefore, once `dk_version` matches, the cached slot is **provably non-lazy**.

#### 3.2 PAAL Architecture: Zero Hot-Path Overhead + Exact Point-of-Import Semantics

`paal` can match CPython's zero-overhead hot path while preserving 100% exact point-of-import semantics across every
layer:

1. **Compile-time inspection (NEVER trigger reification, NEVER cache a placeholder)**:
   - Raw `dict` inspection (`globals.get(name)`, `mod.__dict__.get(name)`) does not invoke `module_getattro` and
     therefore never triggers reification — safe to keep doing.
   - Everywhere `paal` inspects `globals`, `builtins`, or `mod.__dict__` at compile time (`lifter.py:_load_global`,
     `_body_global`, `attributes.py:_off_module`, `calls.py`, `codedicts.py`, `vault/refs.py`, `vault/validation.py`),
     **explicitly check `type(val) is types.LazyImportType`**:
     - If a binding is a `LazyImportType`, **do NOT fold it to `Const`**, **do NOT record it as a `GuardGlobal` /
       `Dep`**, and **do NOT pin it into a vault artifact**. Emit the normal watched `ReadGlobal` (for globals, where
       the watch cell stays empty until resolved) or generic `LoadAttr` / `PyObject_GetAttr` (for module attributes).
   - For module attribute misses (`attr not in mod.__dict__`): **never fold a miss on a `ModuleType` into an
     unconditional `AttributeError` (`Landing`)**, because `attr` may be a pending lazy submodule in
     `interp->imports.lazy_pending_submodules` (or a lazy `__getattr__`). Always fall through to `PyObject_GetAttr` /
     `module_getattro`.
2. **Runtime Global Watchers (`paal/_rt/watches.cc`) — ZERO hot-path cost**:
   - `PaalGlobalWatch` already subscribes to `PyDict_AddWatcher` on `globals` and `builtins`.
   - In `paal_global_watch_fill` and `paal_deps_watch_global`: check `if (PyLazyImport_CheckExact(value))` -> **do NOT
     cache it in `cell->ref` (leave `cell->ref == 0`) and fail `paal_deps_watch_global`**, without resolving it.
   - If a `LazyImportObject` is later written into an already-watched `globals` dict (e.g., inside a conditional
     `lazy import foo`), `paal_global_watcher` fires on `PyDict_EVENT_MODIFIED`, clears `cell->ref = 0`, and invalidates
     any `PaalDepBlock` that depended on that binding.
   - On the hot path, `ReadGlobal` executes its exact existing single-load check (`cell->ref != 0`). If `cell->ref !=
     0`, the value is **guaranteed non-lazy** (zero extra instructions!).
   - On the cold miss (`cell->ref == 0`), the refill helper sees `PyLazyImport_CheckExact(value)` and delegates to
     `_PyEval_LoadGlobalStackRef` (which reifies at the exact execution point and writes the real object back into
     `globals`; on the *next* miss, `paal_global_watch_fill` caches the resolved real object at full speed!).
   - Note: `DICT_MAX_WATCHERS` remains 8 in 3.15 (`MODULE_WATCHER_ID = 2`, `FIRST_AVAILABLE_WATCHER = 3`, leaving 5 slots
     `3..7` — `paal` uses 1).
3. **Direct `llpy` dict readers (MUST check `PyLazyImport_Type`)**:
   - `paal/llpy/runtime.py:paal_load_global` (single-thread direct dict probe): MUST check
     `ob_type == LAZY_IMPORT_TYPE_ADDR` on the loaded `me_value` before returning it; if lazy, bail to
     `_PyEval_LoadGlobalStackRef(tstate, globals, builtins, name)` (which reifies in the winning namespace).
   - `paal/llpy/runtime.py:paal_load_from_dict_or_globals` and `paal_load_from_dict_or_deref`: MUST check
     `ob_type == LAZY_IMPORT_TYPE_ADDR` on the item found in `namespace` / `class_dict` and call
     `_PyLazyImport_Reify(tstate, val, name, ns)` (or delegate to C helper).
   - `paal/llpy/runtime.py:paal_import_name` / `paal_import_from`: update for `oparg >> 2`, `oparg & 0x01` (explicit
     lazy), `oparg & 0x02` (eager), calling `_PyEval_LazyImportName` / `_PyEval_LazyImportFrom`, and ensuring
     `tstate->current_frame` is materialized before `_PyEval_LazyImportName` (so `is_lazy_import_module_level()` sees
     the real frame!).
4. **`paal/rote` (`rote/uops/globals.py`, `rote/uops/attr.py`)**:
   - `rote` mirrors CPython's `dk_version` + `MODULE_WATCHER_ID` contract. It stays sound as long as it mirrors 3.15's
     uops/guards and refuses to specialize/bake any entry whose value is `PyLazyImport_CheckExact`.
5. **Direct `LOAD_NAME` / module-level code**:
   - Module-level code using `LOAD_NAME` calls `_PyEval_LoadName`, which handles `PyLazyImport_CheckExact` natively.
   - Verify `paal` does not bypass `_PyEval_LoadName` anywhere.

---

### 4. `frozendict` (PEP 814) — Layout, Safety, and Immutable Optimizations

#### 4.1 Exact Internal Layout and Invariants (`Include/internal/pycore_dict.h`, `Objects/dictobject.c`)

```c
typedef struct {
    PyDictObject ob_base;
    Py_hash_t ma_hash;
} PyFrozenDictObject;
```

- **Prefix-identical to `PyDictObject`**: `ma_used`, `_ma_watcher_tag`, `ma_keys`, `ma_values` live at the exact same
  offsets as `dict`.
- **Always combined table (`ma_values == NULL`)**: Every `frozendict` constructor (`frozendict_new_untracked`,
  `new_frozendict_untracked`) produces a combined keys table with `ma_values == NULL` and never creates split keys.
- **Permanently immutable after construction**: CPython asserts `can_modify_dict(mp)` (`!_PyObject_GC_IS_TRACKED(mp)`)
  during construction, then calls `_PyObject_GC_TRACK(d)` before returning it. After that, `ma_used`, `ma_keys`, and
  all entries in `ma_keys` **never mutate, never resize, and never free until deallocation**. The only field ever
  written after publication is `ma_hash` (via atomic relaxed store on first `hash()`).
- **Type flags & inheritance**:
  - `PyFrozenDict_Type` inherits directly from `object` (NOT `dict` — does **not** have `Py_TPFLAGS_DICT_SUBCLASS`).
  - Flags: `Py_TPFLAGS_DEFAULT | Py_TPFLAGS_HAVE_GC | Py_TPFLAGS_BASETYPE | Py_TPFLAGS_MAPPING |
    _Py_TPFLAGS_MATCH_SELF` (it **is** subclassable!).
  - Static type version: `_Py_TYPE_VERSION_FROZENDICT = 12`.
  - Shares `dict_dealloc`, `dict_traverse`, `dict_richcompare`, `dict_iter` (producing the exact same
    `dict_keyiterator` / `dict_valueiterator` / `dict_itemiterator` types!), `dict_as_sequence` (`sq_length`,
    `sq_contains`), `_PyDict_Subscript`, and methods `get`, `keys`, `items`, `values`, `fromkeys`, `__reversed__`.

#### 4.2 Safety & Correctness Constraints

- **`eval()` and `exec()` now accept `frozendict` as `globals`!**
  - `PyDict_Watch` rejects `frozendict` (`!PyDict_Check(dict)` -> `ValueError`).
  - `paal/_rt/watches.cc` already checks `PyDict_CheckExact(globals)` before calling `PyDict_Watch`, so it will not
    crash. Note: `paal_load_global` in `llpy/runtime.py` must also handle `frozendict` globals safely (or check
    `PyAnyDict_CheckExact` — and still check `PyLazyImport_CheckExact`, since a `frozendict` namespace can hold a
    `LazyImportObject` which reifies without mutating the `frozendict`!).
- **Do NOT put `frozendict` in `_PURE_KEYS` or `NO_FINALIZER`**:
  - A `frozendict`'s values can be unhashable or define custom `__hash__` / `__eq__` / `__del__`.
  - It IS safe in `IMMUTABLE_TYPES` (the container mapping itself never mutates, just like `tuple`), `TRUTHS`,
    `LENGTHS` / `_SIZES`, `_PURE_ITERS`, and `pure_key_equal_non_tuple` (wait: check whether `frozendict.__eq__` can
    invoke arbitrary `__eq__` on values — yes, just like `tuple`, so only keys with pure-equal values or exact checks
    apply; treat `frozendict` analogously to `tuple` in `types.py`!).
- **Specialized opcodes shared with `dict`**: As noted in §2.1, `BINARY_OP_SUBSCR_DICT` and `CONTAINS_OP_DICT` now
  trigger on `frozendict` too.

#### 4.3 Immutable Optimization Opportunities

Because exact `frozendict` (`ob_type == &PyFrozenDict_Type`) is **permanently immutable and always combined
(`ma_values == NULL`)**:

1. **Zero-synchronization reads on free-threaded builds**:
   - `Length`, `Truth`, `DictItem` (`fd[k]`), `DictGet` (`fd.get(k, default)`), `Contains` (`k in fd`), and
     `VirtualDictIter` over exact `frozendict` require **ZERO `PyMutex` locks, ZERO `ob_tid` / `_PyGC_BITS_SHARED`
     checks, ZERO `TryIncrefCompare` / QSBR retry loops, ZERO `ma_values != NULL` split-table checks, and ZERO
     size-change checks during iteration!**
2. **True cross-call invariance in HIR passes (`ForwardLoads`, `HoistInvariants`, `EliminateGuards`)**:
   - Unlike mutable `dict`, `Length(fd)`, `DictItem(fd, pure_key)`, `DictGet(fd, pure_key)`, and `Contains(fd,
     pure_key)` on an exact `frozendict` are **pure / invariant across arbitrary Python calls and `StoreDictItem`
     mutations**! They can be hoisted out of loops (LICM) and CSE'd across calls just like `tuple` lengths and `str`
     operations.
3. **`frozendict` globals in `eval`/`exec`**:
   - Any non-lazy binding found in a `frozendict` `globals` dict is permanently constant (no dict watcher needed at
     all!), as long as `builtins` is still watched (for keys absent from `globals`).

---

### 5. Free-Threaded, Runtime, Container, and C-API Internal Changes

#### 5.1 Generator Return Protocol and Atomic `gi_frame_state` (MAJOR BREAKING CHANGE)

In `Include/internal/pycore_frame.h`, `Include/internal/pycore_tstate.h`, `Objects/genobject.c`, and
`Python/bytecodes.c`:

- **`PyFrameState` enum was completely renumbered and `FRAME_COMPLETED` was REMOVED**:

| State | 3.14.10 | 3.15.2 |
| --- | --- | --- |
| `FRAME_CREATED` | `-3` | `0` |
| `FRAME_SUSPENDED` | `-2` | `1` |
| `FRAME_SUSPENDED_YIELD_FROM` | `-1` | `2` |
| `FRAME_SUSPENDED_YIELD_FROM_LOCKED` | *(none)* | `3` |
| `FRAME_EXECUTING` | `0` | `4` |
| `FRAME_COMPLETED` | `1` | **REMOVED** |
| `FRAME_CLEARED` | `4` | `5` |

  - `FRAME_STATE_SUSPENDED(S)` is now `(S) >= FRAME_SUSPENDED && (S) <= FRAME_SUSPENDED_YIELD_FROM_LOCKED`.
  - `FRAME_STATE_FINISHED(S)` is now `(S) == FRAME_CLEARED`.
  - `FRAME_OWNED_BY_CSTACK = 4` was removed from `_PyFrameOwner`.
- **New `((_PyThreadStateImpl *)tstate)->generator_return_kind`**:
  - `enum { GENERATOR_RETURN = 0, GENERATOR_YIELD = 1 }`.
  - `gen_send_ex2` now reads `tstate->generator_return_kind` (NOT `gen->gi_frame_state`!) to determine whether
    `_PyEval_EvalFrame` yielded or returned, avoiding a data race when another thread immediately resumes a yielded
    generator!
  - **Every generator return and yield path in `paal`** (`_rt/eval.cc`, `_rt/hir_frames.cc`, `llpy/calls.py`,
    `hir/lowering/{resuming,ends,entries}.py`) MUST set `generator_return_kind` appropriately:
    - On `YIELD_VALUE`: unlink `gen_frame` (`tstate->current_frame = gen_frame->previous; gen_frame->previous = NULL`),
      update `last_profiled_frame`, set `generator_return_kind = GENERATOR_YIELD`, and **last** perform
      `FT_ATOMIC_STORE_INT8_RELEASE(gen->gi_frame_state, FRAME_SUSPENDED + oparg)`.
    - On generator `RETURN_VALUE` / exception finish: set `generator_return_kind = GENERATOR_RETURN` and store
      `FRAME_CLEARED` with release semantics.
- **Atomic CAS on generator entry**:
  - `Objects/genobject.c` now transitions `gi_frame_state` into `FRAME_EXECUTING` using atomic CAS
    (`_Py_GEN_TRY_SET_FRAME_STATE`, spinning with `_Py_yield()` if `FRAME_SUSPENDED_YIELD_FROM_LOCKED`).
  - `paal`'s direct generator-resume paths (`llpy/calls.py`, `hir/lowering/resuming.py`, `_rt/eval.cc`) must mirror
    this atomic CAS and handle `FRAME_SUSPENDED_YIELD_FROM_LOCKED` (bail to slow path / CPython).

#### 5.2 `_PyStackRef` Tag Encoding Unified (`Include/internal/pycore_stackref.h`)

| Constant / Helper | 3.14.10 | 3.15.2 |
| --- | --- | --- |
| `Py_TAG_DEFERRED` | `1` | **REMOVED** -> renamed `Py_TAG_REFCNT = 1` |
| `Py_TAG_BITS` | `1` (`0b01`) | **`3` (`0b11`)** |
| `Py_TAG_PTR` | `0` | `0` (`0b00`) |
| `Py_TAG_REFCNT` | *(was `Py_TAG_DEFERRED`)* | `1` (`0b01`) |
| `Py_TAG_INVALID` | *(none)* | `2` (`0b10`) |
| `Py_INT_TAG` | *(none)* | `3` (`0b11`) |
| `Py_TAGGED_SHIFT` | *(none)* | `2` (value = `(intptr_t)bits >> 2`) |
| `PyStackRef_NULL_BITS` | `0` (or `Py_TAG_DEFERRED`?) | `1` (`0 | Py_TAG_REFCNT`) |
| `PyStackRef_ERROR` | *(none)* | `2` (`Py_TAG_INVALID`) |
| `PyStackRef_IsDeferred` | existed | **REMOVED** -> `!PyStackRef_RefcountOnObject` |

- **CRITICAL**: Because `Py_TAG_BITS` changed from `1` to `3`, EVERY place in `paal` (`_rt/layout.cc`, `cpy/layout.py`,
  `llpy/`, `hir/`, `rote/`) that masks a stackref (`bits & ~Py_TAG_BITS` vs `bits & ~1`), checks `sr == 0` for
  `PyStackRef_NULL`, or tests `Py_TAG_DEFERRED` MUST be audited line by line!
  - Note especially: `PyStackRef_NULL.bits` is now **`1` (`Py_TAG_REFCNT`)**, NOT `0`! (Let's verify exact 3.14 vs 3.15
    `PyStackRef_NULL_BITS` during Phase 2!) Testing `sr == 0` for `PyStackRef_NULL` will break if `sr` carries
    `PyStackRef_NULL_BITS = 1`!
  - Also: `(sr.bits & Py_TAG_REFCNT) != 0` now means "no refcount on object", which is true for deferred pointers (`0b01`),
    `PyStackRef_NULL` (`0b01`), AND tagged ints (`0b11`)! To distinguish a tagged int from a pointer, check
    `(sr.bits & Py_TAG_BITS) == Py_INT_TAG`.

#### 5.3 Critical Section C-API Signature Changes (`pycore_critical_section.h`)

- Internal functions gained `PyThreadState *tstate` as their new first parameter:
  - `_PyCriticalSection_BeginSlow(tstate, c, m)`
  - `_PyCriticalSection2_BeginSlow(tstate, c, m1, m2, is_m1_locked)`
  - `_PyCriticalSection_BeginMutex(tstate, c, m)`
  - `_PyCriticalSection_Begin(tstate, c, op)`
  - `_PyCriticalSection_Pop(tstate, c)`
  - `_PyCriticalSection_End(tstate, c)`
- Public `PyCriticalSection_Begin(c, op)` / `PyCriticalSection_End(c)` moved to the stable ABI (`Include/critical_section.h`
  for PEP 803) and keep their 2/1-arg signatures.
- All `paal/llpy/` and `paal/hir/lowering/` code calling `_PyCriticalSection_BeginSlow` / `_PyCriticalSection_End` or
  emulating critical section push/pop must pass `tstate` (and verify `PyCriticalSection` struct offsets haven't
  shifted).

#### 5.4 Removed, Renamed, Signature-Changed, and Newly Exported `_Py*` Symbols

Verified via `dlsym` against `/om/.pyenv/versions/3.15.2t/lib/libpython3.15t.so` across all 74 private symbols used by
`paal`:

- **Removed / renamed (6 symbols — MUST update)**:
  1. `_PyDict_MergeEx` -> replaced by `_PyDict_MergeUniq(mp, other, &dupkey)` (`paal/llpy/runtime.py:paal_dict_merge`).
  2. `_PyList_AppendTakeRef` -> inline macro only in 3.15 (C++ callers in `_rt/` compile via header; verify `opinfo`/llpy
     don't `dlsym` it).
  3. `_PyLong_Add` -> replaced by `_PyCompactLong_Add(left, right)` returning **`_PyStackRef`** (`paal/rote/uops/arith.py`).
  4. `_PyLong_Subtract` -> replaced by `_PyCompactLong_Subtract(left, right)` returning **`_PyStackRef`** (`paal/rote/uops/arith.py`).
  5. `_PyLong_Multiply` -> replaced by `_PyCompactLong_Multiply(left, right)` returning **`_PyStackRef`** (`paal/rote/uops/arith.py`).
  6. `_PyTuple_FromArray` -> promoted to public **`PyTuple_FromArray`** (`paal/llpy/`, `paal/hir/`).
- **Signature changed (still exported — SILENT ABI TRAP if missed!)**:
  - `_PyDict_LoadGlobalStackRef`: return type changed `void -> PyObject *` (returns the winning `namespace`: `globals`
    or `builtins`).
  - `_PyCriticalSection_BeginSlow` / `_PyCriticalSection2_BeginSlow` / `_PyCriticalSection_End`: gained `tstate` first
    argument (see §5.3).
  - `_PyEval_ImportName`: check signature diff vs `_PyEval_LazyImportName`.
- **Removed public C-API**: `PyWeakref_GetObject` / `PyWeakref_GET_OBJECT` (`paal` already uses `PyWeakref_GetRef`;
  confirm none remain) and `codeobject.co_lnotab`.
- **Newly exported `PyAPI_FUNC` ("Exported for external JIT support")**:
  - `_PyFrame_New_NoTrack`, `_PyList_GetItemRef`, `_PyList_GetItemRefNoLock`, `_PyList_BinarySlice`, `_PyList_Concat`,
    `_PyTuple_BinarySlice`, `_PyTuple_Concat`, `_PyTuple_FromPair`, `_PyTuple_FromPairSteal`, `_PyStolenTuple_Free`,
    `_PyDict_Subscript`, `_PyDict_SubscriptKnownHash`, `_PyDict_StoreSubscript`, `_PyDict_DelItem_KnownHash_LockHeld`,
    `_PyDict_GetKeysVersionForCurrentState`, `_PyDictKeys_GetVersionForCurrentState`, `_Py_dict_lookup`.
  - These can simplify several `paal/_rt/helpers.cc` wrappers in follow-up work if desired.

#### 5.5 `__slots__` on Variable-Size Types (`_Py_AFTER_ITEMS`)

- CPython 3.15 allows `__slots__` on subclasses of variable-size types (`tuple` / `namedtuple`).
- `Objects/typeobject.c` sets `mp->flags |= _Py_AFTER_ITEMS` (`1 << 4`, defined in `Include/descrobject.h`), meaning
  the slot offset is relative to the end of `ob_item[ob_size]`, NOT from the object base!
- `Python/specialize.c` explicitly rejects `dmem->flags & _Py_AFTER_ITEMS` in both `LOAD_ATTR` and `STORE_ATTR`
  specialization.
- **`paal/_rt/plans.cc` (`paal_member_slot_offset`) MUST check and reject `dmem->flags & _Py_AFTER_ITEMS`**, otherwise
  accessing a slot on a `tuple` subclass with `__slots__` will read/write at the wrong offset and corrupt memory!

#### 5.6 Shared `__dict__` and `__weakref__` Descriptors (gh-135228)

- Every heap class previously allocated its own `__dict__` and `__weakref__` `PyGetSetDescrObject` with `d_type == cls`.
- In 3.15, CPython shares a single `__dict__` and `__weakref__` descriptor per interpreter with
  `d_type == &PyBaseObject_Type`.
- Audit `paal/_rt/plans.cc` and `paal/hir/` for any logic inspecting `descr->d_type` on `getset_descriptor` lookups.

#### 5.7 Small Int Range Expanded (`_PY_NSMALLPOSINTS`: `257 -> 1025`)

- Statically allocated immortal small ints now span **`-5 .. 1024`** (was `-5 .. 256`).
- `paal/_rt/layout.cc` already exports `_PY_NSMALLPOSINTS` dynamically, **but three places in `paal` hardcode `256`**:
  1. `paal/hir/passes/refcounts.py:643` (`-5 <= v.args[0].value < 256` -> use `_OBJ.small_int_neg_count` /
     `_OBJ.small_int_pos_count`).
  2. `paal/hir/vault/refs.py:1022` (`-5 <= v <= 256` -> use dynamic `_OBJ` bounds).
  3. `paal/hir/vault/reloc.py:2609` and `:2731` (`-5 <= imm_ref.data <= 256` -> use dynamic `_OBJ` bounds).
- Fixing these eliminates refcount traffic and vault pinning for integers `256..1024` as well!

#### 5.8 Object Header, Container, Freelist, and Allocator Changes

- **`PyObject` (FT) header**: Field order unchanged (`ob_tid`, `ob_flags`, `ob_mutex`, `ob_gc_bits`, `ob_ref_local`,
  `ob_ref_shared`, `ob_type`), with `_Py_ALIGNED_DEF(_PyObject_MIN_ALIGNMENT, uintptr_t) ob_tid`. Verify exact
  `offsetof` / `sizeof` on 3.15.2t against `paal/llpy/containers.py`'s hardcoded `0`/`8`/`16` header writes!
- **`PyListObject` / `Objects/listobject.c`**:
  - `Include/cpython/listobject.h` has 0 lines changed; `_PyListArray` negative-offset capacity header must still be
    checked side-by-side in `Objects/listobject.c`.
  - Free-threaded store ordering tightened: `list_ass_item_lock_held` changed `FT_ATOMIC_STORE_PTR_RELAXED` ->
    `FT_ATOMIC_STORE_PTR_RELEASE`, and `list_ass_subscript_lock_held` replaced `memmove` with
    `ptr_wise_atomic_memmove`. Verify `paal`'s direct list writes (`llpy/containers.py`, `hir/lowering/`) match
    release ordering on shared lists!
- **`PyDictObject` / `PyDictKeysObject` / `PyDictValues`**:
  - Structural layouts of `PyDictObject`, `PyDictKeysObject`, `PyDictValues` unchanged (aside from `PyFrozenDictObject`
    extending `PyDictObject`), but `Objects/dictobject.c` has ~3,200 lines of diff (mostly `frozendict`, lazy-import
    `ReplaceItemIf`, `_PyDict_Or`/`_PyDict_IOr`, and FT locking/QSBR refinements). Must audit `llpy/containers.py`
    and `llpy/runtime.py` dict probes/inserts line by line against 3.15.2 `Objects/dictobject.c`.
- **`PySetObject`**: `Include/internal/pycore_setobject.h` has 0 lines changed; `Objects/setobject.c` has 953 lines of
  diff — verify any mirrored set probing/hashing logic.
- **`_Py_freelists` (`Include/internal/pycore_freelist_state.h`)**:
  - Gained `complexes` (inserted right after `floats`, shifting `ints`, `tuples`, `lists`, `slices`, etc.!) and
    `bytes_writers`. `layout.cc` uses `offsetof`, so offsets update automatically once recompiled.
- **`PyUnicodeObject` (`Include/cpython/unicodeobject.h`, `pycore_unicodeobject.h`)**:
  - `PyASCIIObject.state` moved to named `struct _PyUnicodeObject_state` with `_Py_ALIGNED_DEF(4, ...)`. Verify
    `layout.cc`'s `static_assert(sizeof(ascii_val.state) == sizeof(uint32_t))` and exact bitfield layout on both
    x86-64 and arm64.
- **`PyLongObject`**: Added `_PyLong_InitTag(op)` (`op->long_value.lv_tag = SIGN_ZERO`) and `_PyLong_CheckExactAndCompact`.
  Layout unchanged; verify `llpy/ints.py` freelist allocation initializes `lv_tag` identically.
- **`PyTypeObject`**: `Py_TPFLAGS_MANAGED_DICT` and `Py_TPFLAGS_MANAGED_WEAKREF` now require `Py_TPFLAGS_HAVE_GC`.
  `_PyType_HasFeature` dropped relaxed atomic load on `tp_flags`.
- **`PyModuleObject` (PEP 803 `abi3t`)**: `md_def` replaced by `md_token` + `md_token_is_def`; `md_gil` renamed to
  `md_requires_gil`. `md_dict` remains intact.
- **PEP 803 (`abi3t`)**: Does not affect `paal/_rt` directly (we intentionally bind exact `cp315t` internals), only
  indirectly via the `PyModuleObject` and `PyCriticalSection` header cleanups above.
- **PEP 661 `sentinel` builtin type (`Objects/sentinelobject.c`)**:
  - `PySentinel_Type` has `tp_flags = Py_TPFLAGS_DEFAULT | Py_TPFLAGS_IMMUTABLETYPE` (non-subclassable, non-GC,
    immutable singleton). Safe candidate for `IMMUTABLE_TYPES` and `NO_FINALIZER`!
- **`mimalloc` raw allocator default**: On free-threaded builds, `mimalloc` is now also the default for
  `PyMem_RawMalloc`.

---

### 6. Full `Doc/whatsnew/3.15.rst` Scan — Other Notable Items

- **PEP 831 (Frame pointers enabled by default)**: CPython 3.15 configures with `-fno-omit-frame-pointer` /
  `-mno-omit-leaf-frame-pointer`. Good alignment with `paal`'s stack-frame expectations and `perf`/Tachyon unwinding.
- **Improved `AttributeError` and `delattr` error messages**: CPython 3.15 adds inner-attribute suggestions,
  cross-language builtin method hints (e.g. `.push()` -> `.append()`), and `delattr` suggestions. Check `paal_getattr`
  / `paal_delattr` / `Landing` error-message parity tests.
- **`array.array`**: Added format codes `'e'` (half-float), `'Zf'`, `'Zd'` (complex); `array.typecodes` changed from
  `str` to `tuple`.
- **`base64` / `binascii` rewritten in C**: 2x–100x faster in 3.15 `ceval` — keep in mind when reading future
  `pyperformance` speedup ratios vs 3.14.
- **Generational GC**: Unchanged relative to 3.14.10 (incremental GC was already reverted in 3.14.5+).
- **UTF-8 default encoding (PEP 686)**: `open()` defaults to UTF-8 (no JIT impact, minor test/tooling awareness).
- **Removed stdlib / C APIs**: `co_lnotab` removed (`co_lines()` already used by `paal`? Verify!).

---

### 7. Pin and Build Infrastructure Audit

Files holding `3.14` / `3.14.10` version pins or version assumptions outside `paal/docs/` and `x/`:

- **Source of truth**: `paal/_rt/python.hh` (`PAAL_PY_VERSION`) + `paal/tests/test_pin.py` (enforces exact pin match
  across `pyproject.toml`, `paal/_rt/python.hh`, `ref/cpython`, `paal/pyops/csrc/`, etc.).
- **Build & packaging**: `pyproject.toml` (`requires-python`, classifiers, ruff `target-version = 'py315'`),
  `CMakeLists.txt` (`NAMES python3.14t ...`), `Makefile` (pyenv path), `docker/wheel/Dockerfile` (check if present).
- **Docs & style**: `DEVELOPING.md`, `CODESTYLE.md`, `README.md`, `CAVEATS.md`.
- **Reference submodule**: `ref/cpython` (currently `v3.14.10` -> bump to `v3.15.2`) and extracted `paal/pyops/csrc/`.
- **Local Python build note**: `/om/.pyenv/versions/3.15.2t/bin/python` is already installed on this machine (plain
  `-O3`, `--enable-shared --disable-gil`, no PGO/LTO). For final benchmarking and `.venv` parity with `DEVELOPING.md`,
  build a `3.15.2t-pgo-lto` prefix (`--enable-shared --disable-gil --with-lto --enable-optimizations`, limiting `-j8`).

---

## Part 2: General Upgrade Plan (Mechanism-Level)

The upgrade naturally decomposes into 8 sequential phases, ordered so each layer builds and passes its own tests before
moving up the stack.

### Phase 0: Toolchain, Reference Submodule, and Version Pins
1. Build or point `.venv` at free-threaded CPython `3.15.2t` (start with existing `3.15.2t` for fast iteration; build
   `3.15.2t-pgo-lto` with `<= 8` cores before benchmarking).
2. Update `ref/cpython` to tag `v3.15.2`, refresh extracted CPython DSL sources, and bump the exact version pin
   (`3.15.2`) across the C++ runtime header, build configuration, packaging metadata, and pin tests.

### Phase 1: Bytecode DSL, Opcode Metadata, and Decoder
1. Update the `pyops` DSL parser and analyzer to handle 3.15's `Tools/cases_generator` changes (removed `:type`,
   `replicate(a:b)`, new annotations, `_RECORD_*` uops, refactored trailing-`POP_TOP` macros).
2. Regenerate/reconcile `opinfo` opcode tables, cache sizes (`RESUME` 0->1, `GET_ITER` 0->1, `CALL_FUNCTION_EX` 0->1),
   stack effects (`GET_ITER` +1, `POP_ITER` -2, `END_SEND` -2, `CLEANUP_THROW` 4->3), hand recipes, and pattern
   recognizers.
3. Update the bytecode decoder for the new cache counts, `RESUME` flags/genexpr start, `IMPORT_NAME` oparg encoding
   (`oparg >> 2` + flags), and `LOAD_COMMON_CONSTANT` (12 entries).

### Phase 2: C++ Runtime (`_rt`) ABI, Generators, Monitoring, and Watchers
1. Compile `_rt` against 3.15.2t headers and fix all compile/ABI breaks:
   - `_PY_MONITORING_LOCAL_EVENTS` -> `_PY_MONITORING_UNGROUPED_EVENTS` (16 bytes).
   - `PyFrameState` renumbering, `FRAME_COMPLETED` removal, `generator_return_kind`, atomic CAS + release stores on
     `gi_frame_state`, and `<genexpr>` pre-`RETURN_GENERATOR` prologue in generator creation.
   - `_PyStackRef` `Py_TAG_BITS = 3`, `Py_TAG_REFCNT`, `PyStackRef_NULL_BITS = 1`, `Py_INT_TAG = 3`, and layout exports.
   - Tachyon `last_profiled_frame` updates on frame unlink/pop.
   - `_Py_AFTER_ITEMS` rejection in slot-plan resolution; audit shared `__dict__`/`__weakref__` descriptors.
   - `PyLazyImport_CheckExact` guards in global watch fill and dependency registration (`watches.cc`).
   - Removed/renamed C-API symbols (`PyTuple_FromArray`, `_PyDict_MergeUniq`, critical section `tstate` argument,
     `_PyDict_LoadGlobalStackRef` return value).
2. Verify all layout assertions and runtime unit tests pass against 3.15.2t.

### Phase 3: Side-by-Side Line-by-Line Verification of Mirrored Internals (`cpy`, `llpy`, Lowering)
1. Execute the full verification checklist in **Part 3** below — opening every mirrored block of `paal` code side by
   side with its exact CPython 3.15.2 C implementation.
2. Fix every divergence found, including:
   - All 4 `local_monitors` 11-byte -> 16-byte checks (`calls.py`, `runtime.py`, `entries.py`, `eval.cc`).
   - All `_PyStackRef` tag mask / `NULL` / tagged-int operations.
   - Critical section slow-path signatures (`tstate` first arg) and struct layouts.
   - Atomic release ordering on shared list writes and any dict/set/unicode/long/freelist layout or locking refinements.
   - Hardcoded `256` small-int upper bounds -> dynamic `_OBJ.small_int_pos_count` (`1025`).

### Phase 4: HIR Lifting, Passes, Lowering, and Vault for 3.15 Bytecode Semantics
1. Implement the 2-slot `(iter, index_or_null)` stack protocol across HIR lifting (virtual stack depths, exception
   table depths, `GET_ITER`, `FOR_ITER`, `POP_ITER`, `END_FOR`, `SEND`, `END_SEND`, `CLEANUP_THROW`, removing
   `GET_YIELD_FROM_ITER`) and lowering (including direct `(seq, TagInt(idx))` deopt materialization for
   `VirtualSeqIter` on `list`/`tuple`!).
2. Lift all 12 `LOAD_COMMON_CONSTANT` values to `Const` and update dataclass `__init__` site matching for
   `LOAD_COMMON_CONSTANT 7 (None)`.
3. Update generator/coroutine/genexpr entry, suspension, resumption, and return lowering for `RESUME`'s cache word,
   `<genexpr>` prologues, `generator_return_kind`, and atomic `gi_frame_state` transitions.
4. Update profiling hint sniffing (`hints.py`) for 3.15's new and broadened specializations (`FOR_ITER_LIST`/`TUPLE`
   direct sequences, `FOR_ITER_VIRTUAL`, `GET_ITER_*`, `BINARY_OP_SUBSCR_USTR_INT`, `BINARY_OP_SUBSCR_DICT` /
   `CONTAINS_OP_DICT` accepting `frozendict`, `CALL_EX_*`, `SEND_*`).
5. Update `vault` artifact epoch/relocations/small-int bounds for 3.15.2.

### Phase 5: Lazy Imports (PEP 810) End-to-End Correctness & Test Matrix
1. Wire up `IMPORT_NAME` (`oparg >> 2` + lazy/eager flags -> `_PyEval_LazyImportName` with materialized current frame)
   and `IMPORT_FROM` (`_PyEval_LazyImportFrom`).
2. Add `PyLazyImport_CheckExact` checks to every compile-time dict inspection path, runtime watch refill path, and
   direct `llpy` reader (`paal_load_global`, `paal_load_from_dict_or_globals`, `paal_load_from_dict_or_deref`), and
   forbid eliding `AttributeError` on `ModuleType` attribute misses (lazy submodules!).
3. Build a comprehensive **exact point-of-import test suite** verifying identical execution order and side effects
   between CPython 3.15.2t and `paal` (hooked, hookless, compiled, deoptimized, multi-threaded, and vault-reloaded):
   - Explicit `lazy import mod` and `lazy from pkg import x` (effectful registration on exact first read, never before,
     never on compilation, never on unused branches).
   - `lazy import pkg.sub` (lazy submodule resolution via `pkg.sub` attribute access, including when `pkg` was compiled
     before `sub` was resolved).
   - `-X lazy_imports=all`, `sys.set_lazy_imports('all')`, `sys.set_lazy_imports_filter(...)`, and `__lazy_modules__`.
   - Re-binding a watched global to a `LazyImportObject` after JIT compilation (verifies watcher invalidation!).
   - `LOAD_FROM_DICT_OR_GLOBALS` (class bodies) and `LOAD_FROM_DICT_OR_DEREF` with lazy imports.
   - `frozendict` globals containing a `LazyImportObject` (reifies without mutating namespace).
   - Lazy `__getattr__` on modules and circular lazy-import error behavior.
   - Verify zero hot-path overhead on normal (non-lazy) global loads via disassembly / benchmarks.

### Phase 6: `rote` Tier Update
1. Refresh `paal/rote/_pins.py` fingerprints from 3.15.2's `bytecodes.c`.
2. Update `rote` uops for 3.15's macro splitting (trailing `POP_TOP`, `_RECORD_*`), 2-slot iterators,
   `_PyCompactLong_{Add,Subtract,Multiply}` (`_PyStackRef` returns), broadened dict guards (`_GUARD_NOS_DICT_SUBSCRIPT`,
   `_GUARD_TOS_ANY_DICT`), and lazy-import safety (no baking `PyLazyImportObject`).
3. Keep `paal/rote` completely independent of `paal/hir`.

### Phase 7: `frozendict` (PEP 814) and `sentinel` (PEP 661) Immutable Optimizations
1. Register `frozendict` (and `sentinel`) in HIR type metadata (`IMMUTABLE_TYPES`, `TRUTHS`, `LENGTHS`, `_PURE_ITERS`,
   etc., respecting hashability/finalizer rules).
2. Add lock-free, retry-free, split-free direct lowering for exact `frozendict` (`Length`, `Truth`, `DictItem`,
   `DictGet`, `Contains`, `VirtualDictIter`).
3. Enable cross-call invariance / CSE / LICM on exact `frozendict` reads in HIR optimization passes.
4. Add unit tests covering `frozendict` operations, subclasses, `eval`/`exec` with `frozendict` globals, refcounts,
   and multi-threaded reads.

### Phase 8: Full Verification, Cross-Platform Checks, and Benchmarking
1. Full pytest suite (`paal/tests`, `paal/hir/tests`, `paal/rote/tests`, `paal/hir/vault/tests`, `paal/llpy/tests`).
2. Strict refcount verification (`--hir-refs 8`), hookless mode (`--hookless`), and multi-threaded stress tests.
3. Full stdlib soak (`Lib/test/` under `paal`), including CPython 3.15's new `test_lazy_import` and `test_frozendict`!
4. Cross-architecture verification: `arm64` via `qemu-aarch64` (`x/a64/`) and Darwin C++ compile check (`-U__linux__`).
5. Rebuild `3.15.2t-pgo-lto` (with `<= 8` cores) and run `pyperformance` + `real` benchmarks to verify zero regression
   and measure `frozendict` / small-int / virtual-iterator wins.

---

## Part 3: Line-by-Line Mirrored-Machinery Verification Checklist

During implementation (Phase 3 and surrounding phases), **every single entry below MUST be opened side by side with the
cited CPython 3.15.2 C source** and verified line by line (struct layouts, bitmasks, atomic memory orderings, locking
protocols, refcount/immortality rules, and error paths).

### Subsystem A: Object Header, Refcounts, Immortal/Shared/Deferred, and Freelists

- [x] **`PyObject` FT header & refcount protocol**
  - `paal`: `_rt/layout.cc`, `cpy/layout.py`, `cpy/refcounts.py`, `llpy/containers.py` (hardcoded `0/8/16` header writes),
    `hir/lowering/mirlowering.py`, `hir/lowering/frameless.py`
  - CPython 3.15.2: `Include/object.h`, `Include/internal/pycore_object.h` (`_Py_INCREF`, `_Py_DECREF`, `_Py_TryIncref`,
    `_Py_TryIncrefCompare`, `_Py_IsOwnedByCurrentThread`, `_PyObject_GC_IS_SHARED`, `_Py_SetImmortal`),
    `Objects/object.c`
- [x] **`_PyStackRef` representation & tagging (`Py_TAG_BITS = 3`, `Py_TAG_REFCNT = 1`, `Py_INT_TAG = 3`, `NULL = 1`)**
  - `paal`: `_rt/layout.cc`, `cpy/layout.py`, `cpy/refcounts.py`, `llpy/runtime.py`, `llpy/calls.py`,
    `hir/lowering/{mirlowering,entries,resuming,loops,ends,frameless}.py`, `rote/`
  - CPython 3.15.2: `Include/internal/pycore_stackref.h`
- [x] **Per-thread freelists (`_Py_freelists`, new `complexes` & `bytes_writers` fields) & mimalloc raw default**
  - `paal`: `_rt/layout.cc`, `llpy/containers.py`, `llpy/ints.py`, `llpy/floats.py`, `llpy/slices.py`
  - CPython 3.15.2: `Include/internal/pycore_freelist_state.h`, `Include/internal/pycore_freelist.h`, `Objects/object.c`,
    `Objects/listobject.c`, `Objects/tupleobject.c`, `Objects/dictobject.c`, `Objects/longobject.c`,
    `Objects/floatobject.c`, `Objects/sliceobject.c`

### Subsystem B: Frames, Execution, Generators, Coroutines, Monitoring, and Profiling

- [x] **`_PyInterpreterFrame`, `PyThreadState`, `_PyThreadStateImpl`, `PyCodeObject`, TLBC**
  - `paal`: `_rt/{eval.cc,eval.hh,calls.cc,hir_frames.cc,codestate.cc,layout.cc}`, `llpy/calls.py`, `llpy/runtime.py`,
    `hir/lowering/{entries,resuming,ends,frameless}.py`
  - CPython 3.15.2: `Include/internal/pycore_interpframe_structs.h`, `Include/internal/pycore_interpframe.h`,
    `Include/internal/pycore_tstate.h`, `Include/internal/pycore_code.h`, `Python/ceval.c`, `Python/pystate.c`,
    `Python/frame.c`
- [x] **Generators, coroutines, asyncgens (`PyFrameState`, `generator_return_kind`, atomic CAS, `<genexpr>` prologue)**
  - `paal`: `_rt/{eval.cc,hir_frames.cc,layout.cc}`, `llpy/calls.py`, `hir/lowering/{resuming,entries,ends}.py`
  - CPython 3.15.2: `Include/internal/pycore_frame.h`, `Include/internal/pycore_genobject.h`, `Objects/genobject.c`,
    `Python/bytecodes.c` (`RETURN_GENERATOR`, `YIELD_VALUE`, `RETURN_VALUE`, `SEND*`, `END_SEND`, `CLEANUP_THROW`)
- [x] **Monitoring (`_Py_LocalMonitors` 16 bytes, `eval_breaker`, `instrumentation_version`) & Tachyon `last_profiled_frame`**
  - `paal`: `_rt/{eval.cc,eval.hh,calls.cc,hir_frames.cc,layout.cc}`, `llpy/{calls.py,runtime.py}`,
    `hir/lowering/entries.py`, `bytecode/decoding.py`, `hookless.py`
  - CPython 3.15.2: `Include/internal/pycore_instruments.h`, `Python/instrumentation.c`, `Python/ceval.c`,
    `Include/internal/pycore_tstate.h`

### Subsystem C: Critical Sections and Free-Threaded Locking

- [x] **Per-object `PyMutex` & `PyCriticalSection` / `PyCriticalSection2` (new `tstate` first arg on internal APIs)**
  - `paal`: `_rt/layout.cc`, `llpy/{locks.py,containers.py,runtime.py}`, `hir/lowering/`
  - CPython 3.15.2: `Include/critical_section.h`, `Include/cpython/critical_section.h`,
    `Include/internal/pycore_critical_section.h`, `Include/internal/pycore_lock.h`, `Python/critical_section.c`,
    `Python/lock.c`

### Subsystem D: Containers (`dict`, `frozendict`, `list`, `tuple`, `set`, `slice`, `range`, Iterators)

- [x] **`dict` and `frozendict` (hash table probing, QSBR lock-free reads, `ma_values` split tables, `dk_version`,
  watchers, `_PyDict_MergeUniq`, `PyFrozenDictObject`)**
  - `paal`: `_rt/{watches.cc,layout.cc,plans.cc}`, `llpy/{containers.py,mappings.py,runtime.py}`, `hir/lowering/`,
    `rote/uops/`
  - CPython 3.15.2: `Include/internal/pycore_dict.h`, `Objects/dictobject.c`
- [x] **`list` (`_PyListArray` negative-offset capacity, `FT_ATOMIC_STORE_PTR_RELEASE`, `ptr_wise_atomic_memmove`,
  `_PyList_GetItemRefNoLock`, `list_append` / `list_resize` / `list_pop` / `list_iteritem`)**
  - `paal`: `_rt/{calls.cc,helpers.cc,layout.cc}`, `llpy/{containers.py,seqs.py}`, `hir/lowering/{loops,mirlowering}.py`,
    `rote/`
  - CPython 3.15.2: `Include/cpython/listobject.h`, `Include/internal/pycore_list.h`, `Objects/listobject.c`
- [x] **`tuple` (`PyTuple_FromArray`, freelist, `tuple_iteritem`)**
  - `paal`: `_rt/layout.cc`, `llpy/containers.py`, `hir/lowering/`, `rote/`
  - CPython 3.15.2: `Include/internal/pycore_tuple.h`, `Objects/tupleobject.c`
- [x] **`set` (probing, locking, `set_contains`, `set_add`)**
  - `paal`: `llpy/mappings.py`, `hir/lowering/`
  - CPython 3.15.2: `Include/internal/pycore_setobject.h`, `Objects/setobject.c`
- [x] **Iterators (`_tp_iteritem`, `dictiterobject`, `rangeiterobject`, `listiterobject`, `tupleiterobject`, `map`,
  `filter`, `enumerate`, `zip`)**
  - `paal`: `_rt/layout.cc`, `llpy/{builtins.py,containers.py}`, `hir/passes/escape.py`, `hir/lowering/loops.py`,
    `rote/uops/`
  - CPython 3.15.2: `Objects/listobject.c`, `Objects/tupleobject.c`, `Objects/unicodeobject.c`, `Objects/bytesobject.c`,
    `Objects/dictobject.c`, `Objects/rangeobject.c`, `Objects/iterobject.c`, `Objects/enumobject.c`,
    `Python/bltinmodule.c`

### Subsystem E: Scalars (`int`, `float`, `str`, `bytes`, `bool`, `sentinel`)

- [x] **`int` (`PyLongObject`, `lv_tag`, `_PyLong_InitTag`, `_PY_NSMALLPOSINTS = 1025`, `_PyCompactLong_*`)**
  - `paal`: `_rt/layout.cc`, `llpy/ints.py`, `hir/passes/refcounts.py`, `hir/lowering/{mirlowering,loops}.py`,
    `hir/vault/{refs,reloc}.py`, `rote/uops/arith.py`
  - CPython 3.15.2: `Include/cpython/longintrepr.h`, `Include/internal/pycore_long.h`, `Objects/longobject.c`
- [x] **`float` & `complex`**
  - `paal`: `_rt/layout.cc`, `llpy/floats.py`, `hir/lowering/mirlowering.py`, `rote/uops/arith.py`
  - CPython 3.15.2: `Include/internal/pycore_floatobject.h`, `Objects/floatobject.c`
- [x] **`str` (`PyASCIIObject._PyUnicodeObject_state`, compact ASCII/1/2/4-byte, hash, interning, `USTR_INT` indexing)**
  - `paal`: `_rt/layout.cc`, `llpy/strings.py`, `hir/lowering/`, `rote/uops/`
  - CPython 3.15.2: `Include/cpython/unicodeobject.h`, `Include/internal/pycore_unicodeobject.h`, `Objects/unicodeobject.c`
- [x] **`sentinel` (`PySentinel_Type`)**
  - `paal`: `hir/types.py`, `hir/lifting/lifter.py`, `hir/passes/`, `hir/vault/refs.py`, `llpy/{builtins.py,mappings.py}`
  - CPython 3.15.2: `Objects/sentinelobject.c`

### Subsystem F: Types, Attributes, Descriptors, Slots, Calls, and Inline Values

- [x] **Type MRO/version tags, inline `PyDictValues`, managed dicts/weakrefs, `_Py_AFTER_ITEMS` slots, shared
  `__dict__`/`__weakref__` descriptors, vectorcall / `PyFunctionObject` / `PyMethodObject` / `PyCFunctionObject`**
  - `paal`: `_rt/{plans.cc,noted_types.cc,watches.cc,calls.cc,layout.cc}`, `llpy/{calls.py,runtime.py,mappings.py}`,
    `hir/lifting/attributes.py`, `hir/lowering/`, `rote/uops/{attr,call}.py`
  - CPython 3.15.2: `Include/descrobject.h`, `Include/internal/pycore_typeobject.h`, `Include/internal/pycore_dict.h`,
    `Include/internal/pycore_function.h`, `Objects/typeobject.c`, `Objects/object.c`, `Objects/descrobject.c`,
    `Objects/funcobject.c`, `Objects/methodobject.c`, `Python/structmember.c`, `Python/specialize.c`

### Subsystem G: Modules, Globals, Imports, and Lazy Imports (PEP 810)

- [x] **`PyLazyImportObject`, `_PyLazyImport_Reify`, `MODULE_WATCHER_ID = 2`, `_PyImport_TryLoadLazySubmodule`,
  `PyModuleObject` (`md_token` / `md_requires_gil`), `_PyDict_LoadGlobalStackRef` return value**
  - `paal`: `_rt/{watches.cc,plans.cc,layout.cc}`, `llpy/runtime.py`, `hir/lifting/{lifter,attributes,calls}.py`,
    `hir/vault/{refs,validation}.py`, `rote/uops/{globals,attr}.py`
  - CPython 3.15.2: `Include/internal/pycore_lazyimportobject.h`, `Objects/lazyimportobject.c`, `Objects/moduleobject.c`,
    `Python/import.c`, `Python/ceval.c`, `Python/bytecodes.c`, `Python/specialize.c`

---

## Part 4: Snags

Every non-obvious snag encountered and resolved during implementation and testing:

1. **QBE `amd64/isel.py` and `rega.py` dead-result elimination on `O.casb` / `O.xcasb` (`arm64` QEMU catch!):**
   - CPython 3.15's atomic `gi_frame_state` transitions (`FRAME_EXECUTING -> FRAME_SUSPENDED`) and spinlock releases
     discard the boolean return value of `casb(...)`.
   - On `amd64`, `paal/qbe/amd64/isel.py` initially deleted instructions whose destination had `nuse == 0` (fixed by
     exempting `O.casb` and `O.ldarl`), and lowered `O.xcasb` with `i.to = R`.
   - On `arm64`, `paal/qbe/arm64/isel.py` kept `i.to` as a virtual temp; when `i.to` was dead (`rf == -1`),
     `paal/qbe/rega.py` silently dropped the entire `O.casb`/`O.xcasb` instruction! That left every compiled generator
     on `arm64` stuck in `FRAME_EXECUTING` (`ValueError: generator already executing` on next entry or GC finalization).
   - Fixed in `paal/qbe/rega.py` (rewrite dead `i.to` to `R` for `O.casb`/`O.xcasb` instead of deleting the instruction)
     and `paal/qbe/arm64/{emit,asmemit}.py` (allow `req(i.to, R)` and omit `cset` when unused, preserving byte-identical
     `via_text=True` output). Verified by `_casb_discarded_result` in `paal/llpy/tests/test_llpy.py` and real `aarch64`
     QEMU execution.

2. **`_PyObjectArray_FromStackRefArray` scratch pointer reuse in `_rt/calls.cc`:**
   - CPython 3.15 changed `_PyObjectArray_FromStackRefArray` to allocate or return a scratch pointer that must be freed
     via `_PyObjectArray_Free(args, scratch)` rather than assuming in-place conversion on the caller stack.

3. **2-slot iterator stack protocol subtle interactions (`GET_ITER`, `FOR_ITER`, `POP_ITER`, `SEND`, `END_SEND`,
   `CLEANUP_THROW`, `CalleeFrame.push_null`):**
   - CPython 3.15 `GET_ITER` pushes `(iter, index_or_null)` (`+1` net stack effect; `list`/`tuple` push
     `(seq, TagInt(0))`, other iterables push `(it, NULL)`).
   - `Leaf GET_ITER` inside inlined callees interacts with `CalleeFrame.push_null` and exception-table stack depths
     (`FOR_ITER` jump target pops 2, `POP_ITER` pops 2).
   - In generators, an `is_static_null` Phi for the index slot needed careful handling so `VirtualSeqIter` materializes
     `(seq, TagInt(idx))` cleanly on deopt without touching `NULL` stackrefs.

4. **Super-instruction mid-op `GuardNoFrameObject` and `LOAD_COMMON_CONSTANT` (12 entries):**
   - CPython 3.15 emits `LOAD_COMMON_CONSTANT 7 (None)` inside dataclass `__init__` and `with` cleanup sequences (instead
     of `LOAD_CONST None`), and `LOAD_COMMON_CONSTANT` now covers 12 entries (`AssertionError` through `tuple`).
   - Dataclass constructor matching (`_rt/plans.cc`) and HIR lifting (`lifter.py`) were updated to recognize all 12
     common constants.

5. **`rote` `LONGEST_BACKOFF` (`MAX_BACKOFF = 6`), `_GUARD_BINARY_OP_EXTEND` null guard, and `clone_combined_dict_keys`:**
   - 3.15 raised adaptive backoff max (`MAX_BACKOFF = 6`), required explicit null-guard checks on `_GUARD_BINARY_OP_EXTEND`,
     and required clearing `dk_version = 0` in `clone_combined_dict_keys` so stale global/dict version caches never alias
     cloned keys.

6. **`frozendict` split tables (`dictobject.c:4457-4488`) and `sentinel` quirks:**
   - `frozendict(instance.__dict__)` creates a split-table `frozendict` (`ma_values != NULL`, `dk_kind == DICT_KEYS_SPLIT`)
     sharing the class's `PyDictKeysObject`. Lock-free `dict_probe_dispatch` falls through to `ll_dict_probe_locked`
     (`unicodekeys_lookup_split`) for split `frozendict`s, and `for_iter_virtual_dict(frozen=True)` retains the
     `values != NULL` deopt check (`paal_make_dict_iter_steal` decodes `mode & 4` for `FROZENDICT_*_ADDR`).
   - `sentinel` has a writable `__module__` attribute (so it is NOT in `_NO_FINALIZER_TYPES` — a user object stored on
     `s.__module__` can run `__del__`), and `PySentinel_Type` sets `.tp_richcompare = _Py_BaseObject_RichCompare` so
     `sentinel.__eq__` is a distinct slot wrapper rather than `object.__eq__` (handled explicitly in `lifter.py`).

7. **CPython 3.15t `_Py_Finalize` `types.mutex` deadlock with daemon `paal-jit` thread:**
   - During interpreter shutdown, `_Py_Finalize` sets `_PyRuntime._finalizing` and parks daemon threads in
     `_PyThreadState_HangThread`. If `paal-jit` was inside `apply_type_slot_updates() -> types_stop_world()` while
     holding `types.mutex`, it hung forever holding the lock and deadlocked the main thread in `PyType_Modified` during
     final GC (surfaced in vault subprocess tests).
   - Fixed in `paal/runtime.py` by registering `atexit.register(self._shutdown_at_exit)` on first `JitRuntime.start()`
     and waking cleanly on `stop.wait(...)` so compile threads exit before `_Py_Finalize` begins hanging daemons.

8. **`paal/tools/footprint.py` background compile perturbation during `ptrace` single-stepping:**
   - Under `ptrace` (~5,000x slowdown), background compiles queued by `_compiled_functions()` / `pickle.dump()` or an
     un-warmed wrapper lambda triggered stop-the-world pauses -> `BackEdge` deopts inside `work(40)`.
   - Fixed by disabling JIT counting (`_rt.set_thread_disabled(True)`) around `footprint.py`'s bookkeeping and pre-warming
     the returned `fn` before `wait_jit_idle()` in `paal/tests/test_footprint.py`.

9. **Exact `±2**53` precision for `int / int` and `int <cmp> float` (`test_long`, `test_datetime`):**
   - `Rep.INT` holds signed 59-bit ints (`|x| < 2**58`), whereas IEEE-754 `f64` only represents integers up to `±2**53`
     without rounding. Converting `> 2**53` ints lossily to `f64` caused double-rounding in `int / int`
     (`63050394783186940 / 7`, `5_000_000_000 / 9_999_999_999_999_999`) and wrong results in `int <cmp> float`
     (`(1 << 53) + 1 == float(1 << 53)`).
   - Fixed by adding `exact: bool = False` to `IntToFloat` (emitting an unsigned `(u64)(x + 2**53) < 2**54 + 1` check in
     `mirlowering.py`, whitelisting `1 << 53` and `(1 << 54) + 1` in `vault/reloc.py`, respecting `op.exact` in
     `folding.py`/`hoisting.py`/`loads.py`/`verifying.py`), capping `ll_unbox_number_wide` and `UnboxNumber` constant
     folding at `|x| <= 2**53`, and guarding mixed-phi unboxing in `folding.py`.

10. **CPython 3.15 `check_periodics_at_end` deferral after `LOAD_SPECIAL` (`test_with.InterruptDuringEnter`):**
    - CPython 3.15's `check_periodics_at_end` (`ceval_macros.h:558`) skips `_Py_HandlePending` when
      `frame->instr_ptr[-1].op.code == LOAD_SPECIAL` so a `KeyboardInterrupt` raised inside `__enter__` is deferred into
      the `with` body's exception table range where `WITH_EXCEPT_START` invokes `__exit__`.
    - Implemented the same `load_u8(ip - 2, 0) != LOAD_SPECIAL_OP` check in `paal/llpy/calls.py:paal_check_pending` and
      routed `rote`'s `_CHECK_PERIODIC_AT_END` (`paal/rote/uops/call.py`) through `paal_check_pending`.

11. **Free-threaded lock discipline (`is_unique_unlocked`) across `llpy` & virtual dict iteration (`test_weakref`):**
    - CPython free-threaded writes (even by the owning thread `ob_tid == tid`) MUST acquire `ob_mutex` unless no other
      thread can access the container; otherwise another thread running a weakref callback (`del new.data[k]`) can
      acquire `ob_mutex`, mark `GC_BITS_SHARED`, and mutate `ma_keys` concurrently with a lock-free `dict_store_dispatch`
      on the owning thread (causing GC `SIGSEGV` in `test_threaded_weak_value_dict_copy`).
    - Audited and gated all lock-free `ob_tid == tid && !GC_BITS_SHARED` fast paths across `paal/llpy/mappings.py`
      (`dict_store_dispatch`, `dict_probe_dispatch`, all 4 `dict_probe0_*_inline`, `ll_dict_pop_pure*`, `set_*`,
      `ll_load_managed_dict`, `ll_managed_dict_lacks`), `paal/llpy/seqs.py` (`ll_list_repeat`, `ll_list_store_slice`),
      `paal/llpy/builtins.py` (`_ll_builtin_minmax`, `paal_builtin_list_sort`), `paal/llpy/runtime.py`
      (`ll_namedtuple_new`), and `paal/hir/lowering/loops.py` (`for_iter_virtual_dict`) on `is_unique_unlocked` /
      single-threaded `paal_st_head`, while keeping immutable `frozendict` permanently lock-free across all threads.

12. **CPython 3.15 `_testcapi.call_with_nomemory` bypassing `keep_allocation_hook_in()` (`test_exception_group`):**
    - CPython 3.15 added C `_testcapi.call_with_nomemory(start, stop, func, *args)`, which calls `fm_remove_hooks()`
      directly and swaps allocator tables under the compile thread. Patched `testcapi.call_with_nomemory` inside
      `paal/testing.py:keep_allocation_hook_in()` to toggle counters without removing the hook.

---

## Part 5: Retrospective

The upgrade from CPython **3.14.10t** to **3.15.2t** (`v3.15.2`, free-threaded only, zero backward-compatibility shims,
zero stylistic churn) is complete and thoroughly verified across `amd64`, emulated `arm64`, and Darwin C++ checks.

### Verification Summary (CPython 3.15.2t PGO+LTO, 48-vcore Linux amd64)

| Verification Suite | Command / Configuration | Result |
| --- | --- | --- |
| Static checks & lint | `make fix && make check` (`flake8`, `ruff`, `mypy`) | **0 issues across 652 files** |
| Full pytest suite | `./python -m pytest paal -q -n 44 -p no:cacheprovider` | **3,961 passed, 0 failed**, 167 skipped, 8 xfailed, 214 subtests passed |
| Refcount audit | `./python -m pytest --hir-refs 8 paal/hir/tests paal/llpy/tests` | **620 passed, 0 failed** (plus `test_315_regressions.py` 3/3 under `--hir-refs 4`) |
| Hookless suite | `./python -m pytest --hookless paal/tests` (excl. `test_hookless.py`) | **478 passed, 0 failed** |
| Rote suite | `./python -m pytest --engine rote paal/tests` | **425 passed, 0 failed**, 74 skipped |
| Full stdlib soak (HIR hooked) | `./python -m paal.tools.soak --full --jobs 44` | **111/111 modules, 0 differing** (7 known), 11.1 min (exit 0) |
| Full stdlib soak (HIR hookless) | `./python -m paal.tools.soak --hookless --full --jobs 44` | **110/111 identical** (3 known; sole diff is `test_dis` seeing `INSTRUMENTED_RESUME` from PEP 669 `PY_START`; `test_list_overwrite_local` passes) |
| Full stdlib soak (`rote`) | `./python -m paal.tools.soak --engine rote --full --jobs 44` | **111/111 modules, 0 differing** (5 known), 13.9 min (exit 0) |
| Cross-arch self-compile | `./python x/selfcompile.py --arch both --jobs 16` | **8,055 / 8,065 compiled (99.9%) to both `amd64` and `arm64`, 0 errors** |
| Emulated `aarch64` execution | Cross-compiled CPython 3.15.2t + `paal._rt` under `qemu-aarch64` (`x/a64/`) | **193/193 completed tests passed, 0 failures** (`cpy`+`llpy` 40/40, `rote` 68/68, `hir`+3.15+`runtime` 85/85) |
| Darwin C++20 syntax check | `-U__linux__ -std=c++20 -Wall -Wextra -Werror -fsyntax-only` on all 12 `paal/_rt/*.cc` | **12/12 passed under both `g++` and `clang++`** |
| Architectural invariants | `test_independence.py`, `import paal` opt-in check, `_rt` helper count | `rote`/`hir` strictly independent; `vault`/`viz` zero eager imports; **`29 <= 30` `_rt` helpers** |

### Quiet Performance Sanity Check (CPython 3.15.2t PGO+LTO, Linux amd64)

- **`real` (`./python x/hirbench.py real --columns ceval,hir`)**:
  - `http_ping`: 9.41 ms -> **5.29 ms (0.56x)**
  - `marshal`: 4.60 ms -> **1.69 ms (0.37x)** (faster than 3.14.10t HIR's 1.76 ms)
  - `json_stream`: 5.95 ms -> **2.98 ms (0.50x)** (faster than 3.14.10t HIR's 3.06 ms)
  - `sql_render`: 5.01 ms -> **1.88 ms (0.38x)** (8% faster than 3.14.10t HIR's 2.05 ms)
- **`glue` / `glue2` (`./python x/hirbench.py glue|glue2 --columns ceval,hir`)**:
  - `call_chain` **0.02x**, `kw_calls` **0.03x**, `abc_checks` **0.05x**, `bimorphic` **0.11x**, `type_checks` **0.13x**,
    `dict_items` **0.16x**, `slots_dot` **0.19x**, `try_except` **0.20x**, `method_sum` **0.21x**, `filter_map` **0.23x**,
    `fstrings` **0.25x**, `attr_sum` **0.28x**, `dict_get` **0.30x**, `attr_update` **0.31x**, `make_objects` **0.43x**,
    `str_methods` **0.71x**, `gen_pipeline` **0.81x** (18.3 us — 24% faster in absolute time than 3.14.10t HIR's 24.2 us),
    `await_chain` **0.88x**.
- **`game` / `numeric` (`./python x/hirbench.py game|numeric --columns ceval,hir`)**:
  - `game`: `spectral_norm` **0.03x**, `mandelbrot` **0.05x**, `ray_nt` **0.14x**, `fannkuch` **0.15x**, `ray_dc` **0.16x**,
    `nbody` **0.22x**, `records` **0.22x**, `scheduler` **0.43x**, `fasta` **0.58x**, `binary_trees` **0.63x**.
  - `numeric`: **0.02x–0.04x** across all 7 kernels (`int_loop` 0.02x, `method_loop` 0.02x, `counter_loop` 0.03x,
    `float_accum` 0.03x, `poly_chain` 0.03x, `float_loop` 0.04x, `nested_loop` 0.04x).

### What Was Not Done / Future Notes

- **Real Apple Silicon (`arm64` macOS / Darwin) execution:** Darwin C++ compilation was syntax-checked via `-U__linux__`
  under `g++` and `clang++`, and `arm64` codegen + execution were verified via `selfcompile.py --arch both` and
  `qemu-aarch64` Linux, but macOS 16K pages, W^X (`pthread_jit_write_protect_np`), and weak memory ordering still need a
  real M-series Mac run.
- **`.venv-pyperf`:** Pre-existing `.venv-pyperf` on the host still pointed to 3.14.10t; re-running
  `./python x/pyperfbench.py --setup-venv` will recreate it on 3.15.2t when running upstream `pyperformance`.
