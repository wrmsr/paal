# 73 — Assessment of `baseline` and `rote`, and Design of `paal/hir`

Status: architectural assessment and greenfield design charter
Target runtime: CPython 3.14.10 free-threaded (`3.14.10t`), PGO+LTO release build
Primary arches: Linux/macOS arm64 and Linux amd64 (via `pyqbe` + `pyasm`)
Coexistence policy: `paal/baseline` (`BaselineCompiler` + `OptoCompiler`) and `paal/rote` remain intact and green;
`paal/hir` (`paal.install(engine='hir')`) is a third, independent engine sharing `_rt`, `mir`, `pyqbe`, and `pyasm`

---

## 1. Executive Summary

`paal` currently contains two working JIT engines:
- **`paal/baseline`** (the default built-in engine, comprising the 1:1 `BaselineCompiler` and the feedback-driven
  `OptoCompiler` sharing `baseline/codegen.py` and `baseline/lowering.py`);
- **`paal/rote`** (`engine='rote'`), a single-tier unrolled-interpreter engine that lowers CPython's adaptive bytecode
  families through `pyops`-derived micro-op emitters reading CPython's inline caches in place.

Measured against a release (`--enable-optimizations --with-lto`) 3.14.10t interpreter on real application glue code
(`omcore` HTTP, marshaling, streaming JSON, SQL rendering), `rote` runs at `1.02x–1.26x` of the interpreter (slower)
and `OptoCompiler` runs at `0.62x–0.94x` wall time (`0.55x–0.75x` executed instructions). That is a real achievement
for a pure-Python compiler over free-threaded CPython, but it is still far short of HotSpot/Graal/V8 steady-state
performance on object-oriented glue code.

Stepping back to evaluate **absolute** jitted code quality against historical and state-of-the-art dynamic-language VMs
(Self, HotSpot C2, Graal, V8 Maglev/TurboFan, HHVM HHIR, PyPy, LuaJIT, CinderX):

1. **`paal/rote` has a low theoretical ceiling by design (`~0.9x–1.2x` of `ceval`).** Unrolling bytecode 1:1 attacks
   only interpreter dispatch (~30–35% of `ceval`), leaves frame-stack traffic, refcounting, boxing, and call boundaries
   intact, blocks cross-op constant folding by reading mutable inline caches at runtime, and expands code ~35–40x
   (starving L1i and BTB on wide glue code). `rote` remains permanently valuable as a `ceval`-faithful forcing function
   for the runtime/backend and as an oracle for reading CPython's inline caches, not as a speed tier.
2. **`paal/baseline` (`OptoCompiler`) has proven the right *runtime fast-path mechanisms*, but is trapped in the wrong
   *compiler architecture*.** Guarded type/shape caches, watched globals, biased-refcount fast paths, speculative
   inlining, unboxed values, and deopt-to-`ceval` are the right building blocks. However, implementing them inside a
   **6,017-line single-pass syntax-directed bytecode-to-MIR lowerer** (`lowering.py`) plus **2,156 lines of offset-keyed
   side-tables** (`codegen.py`) means optimizations cannot compose. Five separate ad-hoc mechanisms (`_vstack`,
   `loops.py` carried scratch, `floatlocals.py` bitmask homes, `inline.py` scratch frames, and `forward_frame_slots`)
   each partially reinvent SSA and virtual frames, forcing conservative boxing, guard duplication, and memory barriers
   at every seam between them.
3. **The PEP 523 `eval_frame` hook imposes a self-inflicted warmup and call tax.** Setting `interp->eval_frame` forces
   `ceval` to disable `CALL_PY_EXACT_ARGS`, `LOAD_ATTR_PROPERTY`, `FOR_ITER_GEN`, and `SEND_GEN` process-wide (+15–17%
   on uncompiled code), which only then required a Python-compiled baseline tier to recover from. Because Python
   compilation speed is explicitly accepted as a background warmup cost, **unhooked PGO+LTO `ceval` already dominates
   any Python-compiled baseline tier**.

This document assesses both existing JITs in detail (anchored in live machine code emitted on master), catalogues the
anti-patterns we must leave behind and the techniques we are missing, and proposes **`paal/hir`** (`engine='hir'`): a
clean-slate, `CODESTYLE.md`-compliant third engine built around **hookless `vectorcall` execution**, **inline-cache
profile ingestion**, **watchpoint-driven assumption invalidation**, **multi-frame lazy deoptimization**, and a **flat
CFG-based typed SSA High-Level IR (HIR)** lowering through `pyqbe`.

---

## Part I: Assessment of the Two Existing JITs

### 2. `paal/rote`: Why Unrolled `ceval` Cannot Win on Glue Code (and Why We Keep It Anyway)

`rote` lowers each bytecode in place. For adaptive families (`LOAD_ATTR`, `BINARY_OP`, `CALL`, etc.), `rote/site.py`
loads the live opcode byte from the running thread's `_Py_CODEUNIT` array (`frame->tlbc`), branches to compiled micro-op
emitters (`rote/uops/*`) for up to two specialized forms observed in a snapshot, and falls back to the adaptive counter
protocol (rationing exits to `ceval` when specialization is needed) and generic baseline lowering.

From a systems perspective, `rote` hits four fundamental limits:

1. **Amdahl's Law on the Dispatch Loop:** In `http_ping` (`docs/70` §2), `ceval`'s eval loop accounts for only 35% of
   instructions; 65% are attribute/dict lookups, frame/call management, refcounting, allocation, and C leaves. Even if
   unrolling reduced dispatch overhead to zero at zero cost, two-thirds of the program would be untouched.
2. **Instruction-Cache and BTB Blowup:** Because each site emits opcode dispatch, specialized micro-op guards, inline
   refcount diamonds, adaptive backoff logic, and generic fallback (~747 bytes/site across the benchmark suites), wide
   glue code (7,447 distinct bytecodes per HTTP request) expands from `ceval`'s hot ~236 KB loop into ~1 MB of executed
   machine code. As `perf` confirmed in `docs/70` §3, front-end starvation eats more cycles than unrolling saves.
3. **Dynamic Cache Reads Block Static Optimization:** Because `rote` never bakes assumptions or invalidates compiled
   code when caches mutate, it must check `bytecode[offset] == FORM_OPCODE` and load `type_version`, `keys_version`,
   `offset`, and `descr` from `%r12` (the bytecode array) *on every execution*. Neither `rote` nor QBE can fold offsets,
   hoist loop-invariant type guards, or propagate types from one instruction to the next.
4. **Cold-Path Routing on Python Calls:** In `rote/site.py:lower_site`, `miss` and `generic` are unconditionally marked
   `cold=True`. Because PEP 523 disables `CALL_PY_*` specializations in `ceval`, Python-to-Python `CALL` sites have
   `forms = []`. Consequently, every Python call in `rote` tests `op == CALL` in the hot block, **takes a branch into
   `.cold`**, tests for `function`/`method` in `HOPELESS`, jumps to `generic` (also `.cold`), calls `paal_rt_call_py`,
   and jumps back to the hot block—guaranteeing taken branches and fragmented code layout on the hottest glue operation.

**Why Baseline/Template JITs Exist Elsewhere, and Not Here:** V8's Sparkplug, JavaScriptCore's Baseline JIT, and
HotSpot's C1/Template Interpreter exist *only* because they are written in C++ and compile in microseconds, bridging
the gap between a slow AST/bytecode interpreter and a heavy C++ optimizing compiler. In `paal`, the compiler is written
in Python (~50–500 ms/function) while the host runtime already ships a PGO+LTO adaptive specializing interpreter.
Spending hundreds of milliseconds of background CPU to emit unoptimized baseline code (`rote` or `BaselineCompiler`)
loses on warmup *and* loses on steady-state speed.

**What `rote` Remains For:** `rote` is an ideal permanent citizen of the repo as (a) an end-to-end correctness and
coverage forcing function for `_rt`, `cpy`, `mir`, `pyqbe`, and `pyasm`, (b) a clean micro-op reference pinned against
`bytecodes.c`, and (c) the home of `rote/dsl.py` and `rote/snapshot.py`, whose ability to decode CPython's live adaptive
inline caches can feed `hir` directly without running an instrumented baseline tier.

---

### 3. `paal/baseline` (`OptoCompiler`): Right Mechanisms, Non-Composing Architecture

`OptoCompiler` outperforms `ceval` on glue workloads because it bets on stability: monomorphic/bimorphic receiver
guards, instance inline-value and slot loads, watched module/builtin globals (`PyDict_AddWatcher`), inline biased
refcounting, speculative pure/cold-path body splicing, constructor splicing, and unboxed `int`/`float` operations with
deopt-to-`ceval` recovery.

Yet `OptoCompiler` is architecturally boxed in because **it has no Optimizing IR**. Its pipeline is:

```text
CodeType -> frontend.decode (bytecode CFG)
         -> codegen.py (2,156 LOC: 25+ separate offset-keyed analysis dicts)
         -> lowering.py (6,017 LOC: single-pass bytecode -> MIR + cpy Macros)
         -> cpy/pipeline.legalize (local slot forwarding, 1-bit tag state, macro expansion into CFG diamonds)
         -> pyqbe (untyped machine-level SSA, where every C Call is an opaque memory & caller-save barrier)
```

#### 3.1 Live Dissection: What `OptoCompiler` Actually Emits on Ideal Glue Code

Consider a canonical 4-line glue loop over a frozen dataclass:

```python
@dc.dataclass(frozen=True)
class Item:
    qty: int
    price: int
    def total(self) -> int:
        return self.qty * self.price

def sum_totals(xs: list[Item]) -> int:
    s = 0
    for x in xs:
        s += x.total()
    return s
```

When warmed on master, `OptoCompiler` reports every applicable optimization firing: `Item.total` is **inlined** at
offset 38, its body is **specialized** (`int:mul`), `x.total` hits the **method cache**, `+=` is **specialized**
(`int:add`), and `s` is **loop-carried unboxed** (`loop_carried: (1,)`). Yet the compiled function is **5,094 bytes**
of x86-64 code, and every single iteration of the `for` loop executes ~180 machine instructions including **two C
allocator calls**:

1. **Unboxed Values Are Repeatedly Boxed and Immediately Re-Unboxed Across Seams:**
   - `s` lives unboxed in `%r15` (`loop_carried`). Bytecode evaluates `s += x.total()` by pushing `s`
     (`LOAD_FAST_BORROW`), pushing `x`, loading `.total`, calling it, and running `BINARY_OP +=`.
   - Because `LOAD_ATTR total` is not transparent to deeper `_Unboxed` entries on `_vstack`, `_Lowering` calls
     `_materialize()` before `LOAD_ATTR`—**calling `PyLong_FromSsize_t(%r15)` in C on every iteration** to box `s` into
     `frame->localsplus[112]`!
   - `[inline Item.total]` unboxes `x.qty` and `x.price`, multiplies them in `%rdi`, checks compact range `±2**30`, and
     then at `[inline Item.total] RETURN_VALUE` **calls `PyLong_FromSsize_t(%rdi)` in C** because top-level inlined
     calls must produce a boxed `PyObject*` in `localsplus` to match their non-inlined miss path.
   - Immediately afterward, `46 BINARY_OP +=` loads both freshly boxed `PyLong*` pointers from `localsplus`, **re-guards
     `Py_TYPE == &PyLong_Type` on both, re-guards compactness on both, re-unboxes both (`(1 - (tag & 3)) * digit`)**,
     adds them into `%r15`, and runs inline `Py_DECREF` sequences on both temporary boxes!
2. **Redundant Guards on the Exact Same Object Within 30 Instructions:**
   - `18 LOAD_ATTR total` checks `Py_TYPE(x) == Item`, `Item->tp_version_tag == 133463`, `InlineValues(x)->valid != 0`,
     and `Item->ht_cached_keys->dk_version == 237`.
   - Two instructions later, `[inline Item.total] 4 LOAD_ATTR qty` loads `Py_TYPE(x)` again, checks
     `tp_version_tag == 133463` **a second time**, and checks `InlineValues(x)->valid != 0` **a second time**.
   - Ten instructions later, `[inline Item.total] 26 LOAD_ATTR price` loads `Py_TYPE(x)` **a third time**, checks
     `tp_version_tag == 133463` **a third time**, and checks `InlineValues(x)->valid != 0` **a third time**.
   - QBE's GVN and load-elimination *cannot* remove these duplicates because `SrTryNewCompareStrong` between `qty` and
     `price` expands into a diamond whose cold shared-ref arm contains `call $paal_try_incref_compare_strong` and merges
     back before `price`. To QBE, a `call` on any predecessor path clobbers all memory (`ob_type`, `tp_version_tag`,
     `InlineValues->valid`).
3. **Zero Loop-Invariant Code Motion (`FOR_ITER`):**
   - On every iteration, `FOR_ITER` reloads `iter` from `104(%rbx)`, checks `Py_TYPE(iter)` against `list_iterator`,
     `tuple_iterator`, *and* `range_iterator` (emitting dead tuple and range iterator loops inline!), verifies
     `iter->ob_tid == tid`, `iter->ob_ref_local == 1`, `iter->ob_ref_shared == 0`, `iter->it_seq != NULL`, and
     `list->ob_tid == tid || (list->ob_gc_bits & SHARED)`, and reloads `ob_size`, `ob_item`, and `allocated`. None of
     the iterator's identity or ownership can change across a pure loop body, yet nothing hoists to a preheader.
4. **Unnecessary Refcount Traffic and Inverted Branch Order on Primitives:**
   - `FOR_ITER` increfs `x` and `STORE_FAST x` decrefs the previous iteration's `x` in `localsplus`.
   - Inside `Item.total`, `qty` and `price` are `SrTryNewCompareStrong`-incref'd just to read their 32-bit digit and
     then `Py_DECREF`'d 15 instructions later. Moreover, `cpy/expand.py:_sr_try_new_compare[_strong]` still uses
     `owned_hot` (testing `ob_tid == tid` *before* `immortal`), so cached small ints (`ob_tid == 0`, `immortal`) always
     fail the first branch and jump.

In a HotSpot C2 / Graal / V8 Maglev-TurboFan style compiler, that loop body compiles to **~15–20 machine instructions,
zero C calls, zero heap allocations, zero refcount stores, hoisted iterator checks in the preheader, and a single shape
guard on `x`**.

---

### 4. What We Are Doing That We Shouldn't Be (Anti-Patterns to Retire in `hir`)

To prevent future work from repeating `baseline`'s trajectory, `paal/hir` explicitly rejects five patterns:

1. **Never optimize during bytecode decoding/lowering.**
   `baseline` accumulated `_vstack`, `LoopCarryPlan`, `FloatLocalsPlan`, `_InlineCtx`, and `forward_frame_slots` because
   it lowered bytecode directly to untyped MIR. Each mechanism works only on a narrow syntactic shape and forces
   materialization barriers against all the others. In `hir`, bytecode lifting does *one* job: construct canonical SSA
   HIR with `FrameState`s. All optimization happens as composable HIR->HIR passes.
2. **Never install a global PEP 523 `eval_frame` hook for normal execution, and never run a Python-compiled baseline
   tier.**
   Installing `interp->eval_frame` penalizes every uncompiled Python call by ~460 instructions (+15–17% across real
   apps) by disabling `ceval`'s inline frame-push specializations. Leave `ceval` unhooked; enter compiled code via
   per-function `vectorcall` and direct JIT-to-JIT calls.
3. **Never emit eager physical `_PyInterpreterFrame` setup/teardown on the fast path of inlined calls.**
   `docs/71` §7 proposed lifting the inliner's purity restriction by reserving and initializing a real 12-field
   `_PyInterpreterFrame` on `tstate->datastack_top` inline around every impure spliced body (~40–65 instructions).
   HotSpot, Graal, V8, and Self never push physical frames for inlined calls—even callees with stores, allocations,
   loops, or nested calls. Paying 50 instructions of frame bookkeeping to inline a 2-line setter (`self._state = s`)
   destroys the exact glue-code win inlining exists for. Purity must be lifted via **multi-frame lazy deoptimization**
   (reconstructing physical frames *only* on the cold deopt/exception bailout path, or lazily right before an
   un-inlined call-out).
4. **Never expand refcounting into multi-block CFG diamonds + C `call`s before middle-end optimization—or let cold
   helper calls clobber hot registers.**
   Expanding every refcount op into 3–5 basic blocks with a `call $Py_DecRef` before GVN/LICM explodes block counts
   10x, blinds load elimination with fake memory barriers, and forces QBE's spiller to treat all 9 caller-saved GPRs as
   clobbered across every live range that spans a cold slow path.
5. **Never poll runtime version tags when CPython provides invalidation watchers, and never emit indirect register calls
   (`movabs $addr, %rax; call *%rax`) where relative direct calls can reach.**
   Polling `tp_version_tag`, `func_code`, `func_defaults`, and `func_globals` on every execution wastes instructions,
   64-bit immediates, and memory loads on metadata that almost never mutates; `movabs + call *%rax` floods the CPU's
   indirect branch predictor across wide code (`docs/70` §3).

---

## Part II: Proposal — `paal/hir` (`engine='hir'`)

### 5. System Architecture & Execution Lifecycle

`paal/hir` adopts HotSpot's division of labor, adapted to CPython 3.14.10t's strengths (where the host interpreter
already specializes and profiles):

```text
  [Tier 0: Unhooked CPython 3.14.10t ceval]
      - Runs at 100% PGO+LTO speed (CALL_PY_EXACT_ARGS, FOR_ITER_GEN, SEND_GEN, LOAD_ATTR_PROPERTY all active)
      - Populates adaptive inline caches on every thread's TLBC for free
      - Hotness detected via sys.monitoring PY_START -> returns DISABLE per code object once threshold reached
                                   │
                                   ▼  (background compile thread(s))
  [Profile & Assumption Ingestion]
      - Snapshot CPython's adaptive inline caches (via rote/dsl + rote/snapshot)
      - Resolve type/function versions via lightweight watcher-fed registries (zero heap walks, zero STW)
      - Register compile-time assumptions with PyType_AddWatcher / PyFunction_AddWatcher / PyDict_AddWatcher
      - (Optional fallback: brief targeted site recording only when a hot function still has opaque hot sites)
                                   │
                                   ▼
  [paal/hir Optimizing Compiler]
      1. Bytecode -> Typed SSA HIR + FrameState builder
      2. Speculative Inlining (HIR graph splicing + chained FrameStates; NO purity restriction)
      3. Canonicalization, Constant Folding & Sparse Conditional Type Propagation
      4. Dominator Guard Elimination & Path-Sensitive Shape/Type Narrowing
      5. Loop Analysis, Loop Versioning & LICM (preheader guard/load hoisting)
      6. Partial Escape Analysis (PEA) & Allocation Sinking
      7. PEP 703 Refcount Elision, Borrow Subsumption & Zero-RC Primitive Unboxing
      8. Lowering to MIR + Deopt Descriptor Table + Cold-Call Preservation Thunks
                                   │
                                   ▼
  [Backend & Code Installation]
      - pyqbe (with preserve_most cold-call convention + arena-relative direct calls) -> pyasm -> 2MB CodeMemory
      - Dual entrypoints:
          (a) External PyFunctionObject->vectorcall (from ceval / C callers)
          (b) Internal Direct JIT Entry (register ABI + callee-managed/lazy frame for JIT-to-JIT calls)
```

#### 5.1 Hotness Detection Without PEP 523

Instead of an `eval_frame` hook intercepting every call in the process:
- `hir` acquires a free `sys.monitoring` tool ID (`sys.monitoring.OPTIMIZER_ID` or a dedicated free ID, leaving
  `DEBUGGER_ID` and `PROFILER_ID` untouched) and enables `PY_START` globally.
- A tiny C callback in `_rt` increments an atomic counter on the code object's `co_extra` slot. Before threshold, that
  callback fires at most `threshold` times (e.g., 20–50) per code object in the entire lifetime of the process; the
  moment a code object crosses `threshold`, the callback enqueues the compile request (capturing the calling frame's
  `f_globals`/`f_builtins`/function weakref just as `docs/63` established) and **returns `PyMonitoring_DISABLE`**,
  which instructs CPython to de-instrument that code object permanently.
- Once warm, steady-state interpreted execution of cold/uncompilable functions pays **0.0%** hook overhead.
- If an external debugger/profiler (`sys.settrace`, `pdb`, `sys.monitoring` on another tool ID) attaches, `hir`
  respects it via the eval-breaker / instrumentation-version check and falls back to `ceval`, preserving `docs/41`
  debugging fidelity.

#### 5.2 Entering Compiled Code via `vectorcall` + Function Watchers (Zero Stop-The-World)

- Every compiled Python function gets two native entrypoints in its `CodeMemory` allocation:
  1. **External `vectorcall` entrypoint (`(PyObject *callable, PyObject *const *args, size_t nargsf, PyObject *kw)`):**
     Set on `PyFunctionObject->vectorcall`. When `ceval` or C calls the function, `ceval`'s `_DO_CALL` sees a custom
     `vectorcall` and invokes it directly. Exact positional calls push the root `_PyInterpreterFrame` on
     `tstate->datastack_top`, move/incref args, and jump into the compiled body; default/keyword/*args shapes bind via
     shared `_rt` helpers before entering.
  2. **Internal Direct JIT entrypoint:** Known JIT-to-JIT calls that weren't inlined call the target's direct entrypoint
     via a PC-relative `call rel32` / `bl` without going through `PyObject_Vectorcall`, argument-array packing, or
     `co_extra` lookup.
- **Avoiding Stop-The-World on Installation:** CPython's public `PyFunction_SetVectorcall` stops the world under
  `Py_GIL_DISABLED` to clear `func_version` atomically with `vectorcall`. We must preserve `docs/63`'s zero-STW rule:
  - Because `PyFunctionObject->vectorcall` is a function pointer whose old target (`_PyFunction_Vectorcall`) and new
    target (`paal_hir_vectorcall`) have the **exact same C signature and semantics**, storing `func->vectorcall` with
    release semantics (and clearing `func_version` or invalidating via watcher) is Benignly Race-Free: a concurrent
    reader in `ceval` that saw the old `func_version` pushes an interpreted frame and runs the exact same function
    correctly one last time; any subsequent reader sees `vectorcall`.
  - **Snapshot Call Caches *Before* Clearing `func_version`:** As `docs/70` §7.B discovered, a function with a custom
    `vectorcall` has `func_version == 0`, so `ceval` stops specializing *future* `CALL` sites targeting it. Therefore,
    `hir` snapshots inline caches and records `(func_version -> weakref(func))` in a lightweight watcher-maintained map
    *before* installing `vectorcall` (and `PyFunction_AddWatcher` records newly created functions/closures of already
    compiled `PyCodeObject`s so closures created per-call can also receive the `vectorcall` entrypoint).
- **Generators and Coroutines Without PEP 523:**
  - Uncompiled generators/coroutines run in `ceval` with `FOR_ITER_GEN` and `SEND_GEN` fully active (no hook penalty).
  - Compiled `hir` callers driving a compiled generator/coroutine at `FOR_ITER` or `SEND` check `gi_code`'s compiled
    generator entry and resume it **directly** without `tp_iternext` -> `gen_send_ex2`.
  - Note for C-driven coroutines (`_asyncio` C `Task` calling `PyIter_Send` -> `coro_am_send` -> `_PyEval_EvalFrame`):
    because an `async def` function's *creation* call (`coro = fn(...)`) still enters `fn->vectorcall`, `hir` retains a
    clean seam to either drive child `await` chains natively from a compiled top-level coroutine or wrap/hook coroutine
    resumption later if C-event-loop benchmarks demand it, without taxing synchronous code.

---

### 6. The Core Representation: Flat CFG-Based Typed SSA HIR

#### 6.1 Why Flat CFG-SSA (Maglev / HHIR / CinderX) Rather Than Sea-of-Nodes

HotSpot C2 and early V8 TurboFan used Sea-of-Nodes, where control and data float together in one dependence graph.
Modern industrial JITs (V8 **Maglev**, V8 **Turboshaft** which replaced TurboFan's Sea-of-Nodes backend, Meta's **HHVM
HHIR** and **CinderX HIR**, and .NET RyuJIT) overwhelmingly favor **explicit BasicBlock CFGs containing flat lists of
typed SSA instructions**:
- In Python, almost every non-trivial operation has ordering constraints (guards, refcount lifetimes, exception/deopt
  points, heap stores). In Sea-of-Nodes, threading effect/control chains through hundreds of nodes and scheduling them
  back into basic blocks is complex, slow in Python, and notoriously prone to mis-scheduling bugs.
- In a flat CFG-SSA IR, block order and instruction order are explicit at all times, passes (dominator CSE, LICM, PEA,
  RC elision) are simple linear sweeps over RPO blocks, dumps are human-readable, and invariant checking (`verify()`)
  is fast and exact.

#### 6.2 Values, Type Lattice, and Physical Representations

Every SSA `Value` in `hir` carries two distinct pieces of static metadata:

1. **Semantic Type (`HirType` lattice):**
   - `Top` (any Python value)
   - `Object` -> `ExactType(cls)` | `SubType(cls)`
   - Builtin lattice refinements: `NoneType`, `Bool`, `Int` -> `CompactInt` -> `SmallInt`, `Float`, `Str`, `Bytes`,
     `List`, `Tuple(length: int | None)`, `Dict`, `Function(code | None)`
   - `KnownConst(obj)` (singleton/constant pointer with known immortality and exact type)
   - `Bottom` (unreachable)
2. **Physical Representation (`Rep`):**
   - `TaggedRef` (`_PyStackRef` 64-bit word, tag bit known or unknown)
   - `OwnedObj` (`PyObject*` with an owned reference)
   - `BorrowedObj` (`PyObject*` guaranteed live by a dominating owner—no refcount owned by this temp!)
   - `Int64` (unboxed signed 64-bit integer)
   - `Float64` (unboxed IEEE-754 double)
   - `Bool1` (unboxed 0/1 condition flag—feeds branches directly without materializing `Py_True`/`Py_False`!)
   - `VirtualObj` (non-escaping allocation tracked by PEA—has no runtime register until sunk/materialized!)

**Crucial Invariant — Representation Conversions Are Explicit HIR Nodes:**
`BoxInt(v: Int64) -> OwnedObj`, `UnboxCompactInt(v: BorrowedObj) -> Int64`, `BoxBool(v: Bool1) -> BorrowedObj`,
`Borrow(v: OwnedObj | TaggedRef) -> BorrowedObj`. Because conversions are explicit pure SSA nodes:
- `UnboxCompactInt(BoxInt(x))` simplifies to `x` *everywhere*—across expressions, across basic blocks, across loop
  `Phi`s (subsuming both `loops.py` and `floatlocals.py` with zero special machinery!), and across inlined call return
  boundaries.
- `COMPARE_OP` produces `Bool1`; if consumed by `POP_JUMP_IF_FALSE`, `Branch(cond: Bool1)` consumes the flag directly
  and `Py_True`/`Py_False` is never materialized unless the `Bool1` also appears in an escaping value use.

#### 6.3 Symbolic `FrameState`s: Complete Elimination of `localsplus` Traffic in HIR

During bytecode-to-HIR lifting, `frame->localsplus` and `frame->stackpointer` **are never read or written**. Instead:
- The lifter runs abstract interpretation over the bytecode CFG maintaining `[local_0, ..., local_n]` and
  `[stack_0, ..., stack_k]` as Python lists of SSA `Value`s, inserting `Phi` nodes at block merge headers (computing
  loop/join phis via standard Braun et al. "Simple and Efficient Construction of SSA Form" or RPO block-state sealing).
- Whenever the lifter emits an instruction that may **deoptimize**, **raise an exception**, or **observe the frame**
  (an un-inlined call), it attaches an immutable **`FrameState`**:

```python
@dc.dataclass(frozen=True)
class FrameState:
    code: types.CodeType
    bc_offset: int                       # exact resume offset (prefix-aware for EXTENDED_ARG!)
    locals: tuple[Value | None, ...]     # None = unbound local (NULL stackref)
    stack: tuple[Value, ...]             # live operand stack at bc_offset
    action: DeoptAction                  # ReexecuteAtOffset | ResumeAfterCall(dst_slot) | RaiseIntoHandler
    parent: FrameState | None = None     # caller's FrameState when inside an inlined callee!
```

- Because every `Value` referenced in a `FrameState` is a normal SSA `Value` (whether `BorrowedObj`, `OwnedObj`,
  `Int64`, `Float64`, `Bool1`, or `VirtualObj`), optimization passes can freely unbox ints/floats, eliminate redundant
  loads, and virtualize allocations *without touching frame memory*, provided every `Value` reachable from a live
  `FrameState` remains computable (or rematerializable) at that point!

#### 6.4 Fine-Grained Effect and Alias Taxonomy

To prevent QBE's "every `Call` clobbers the universe" blindness, every HIR instruction declares an explicit `Effect`
mask:
- `NONE` (pure arithmetic, unboxing, tag manipulation, constant loads)
- `READS_TYPE` (`ob_type`—immutable for almost all objects; only `__class__` assignment on heap types can mutate it!)
- `READS_INLINE_VALUES` / `WRITES_INLINE_VALUES` (`InlineValues(obj)->valid` and inline attribute slots)
- `READS_SLOTS` / `WRITES_SLOTS` (`__slots__` member offsets)
- `READS_SEQ_ITEMS` / `WRITES_SEQ_ITEMS` (`tuple` items are immutable!; `list` items/size can mutate on `WRITES_HEAP`)
- `INC_DEC_REF` (`IncRef` leaves heap fields untouched; `DecRef` of known non-finalizer types—`int`, `float`, `str`,
  `bytes`, `bool`, `NoneType`, or tuples of them—**cannot run `__del__` or arbitrary Python**, so it *never* clobbers
  `ob_type`, `InlineValues`, dict versions, or list sizes!)
- `ALLOCATES` (`BoxInt`, `BoxFloat`, `tp_alloc`—may trigger cyclic GC scan, so live heap pointers must be GC-rooted,
  but cannot mutate non-finalizable types or local state unless finalizers run)
- `DEOPTS` (transfers control out to cold deopt reconstruction; never rejoins the hot path!)
- `CALLS_PYTHON` (full barrier: may mutate heap, types, dicts, lists, and inspect/mutate `f_locals` via PEP 667)

Notice the immediate payoff on `sum_totals`: reading `x.qty` (`CompactInt`) and `x.price` (`CompactInt`) has effect
`READS_INLINE_VALUES` (and even if a shared-ref `DecRef` occurs on an `int`, `DecRef(Int)` cannot run `__del__`!). Thus
`CheckType(x, Item)` and `CheckInlineValuesValid(x)` remain 100% valid across the entire loop body, collapsing 3×
duplicate type/valid guards into **one**.

---

### 7. Multi-Frame Lazy Deoptimization & General Inlining

#### 7.1 Lifting the Purity Wall

In `paal/baseline`, `plan_is_pure` rejects 50–85% of plain call sites in real programs (`docs/71` §3) because an
inlined body has no frame and deopts by re-running the entire `CALL` from the start.

In `paal/hir`, **inlining is pure HIR graph splicing before optimization passes**, with **no purity requirement**:
- Callees may mutate attributes (`self._state = s`), mutate containers (`lst.append(x)`), allocate objects, branch,
  raise/catch exceptions, contain loops (subject to size budgets), use closures/cells, bind defaults/kwonly args, or
  call further functions.
- When Caller `F` at `CALL` `c_off` inlines Callee `G`, `G` is lifted to HIR with every `FrameState` inside `G` given
  `parent = caller_frame_state_at_c_off` (where `caller_frame_state_at_c_off`'s operand stack has popped `G`'s call
  window and has `action = ResumeAfterCall`). Nested inlining of `H` inside `G` simply extends the `parent` chain to
  depth $k$.
- **On the fast path:** Zero `_PyInterpreterFrame`s are pushed or popped for `G` or `H`. Arguments pass directly as SSA
  `Value`s; return values merge at a join block as an SSA `Phi` (preserving unboxed `Int64`/`Float64`/`VirtualObj`
  representations!).

#### 7.2 How Multi-Frame Bailout Reconstruction Works

When a guard fails (or an unhandled exception is raised by a leaf) inside an inlined callee chain
`F0 (root) -> F1 -> ... -> Fk` at `DeoptId`:

1. **Cold Deopt Stub:** Generated in `.cold`, spills live GPRs/XMMs to a stack scratch area, and returns a deopt
   sentinel after calling `_rt.hir_materialize_deopt(tstate, root_frame, deopt_table, deopt_id, reg_spill_base)`.
2. **Value & Virtual-Object Materialization (in `_rt`):**
   - Walks the `DeoptDescriptor` for `deopt_id`.
   - First allocates and populates any `VirtualObj` instances (PEA) present in the `FrameState` chain (handling diamond
     aliasing so two slots referencing the same `VirtualObj` receive the *same* allocated `PyObject*`!) and boxes any
     `Int64` / `Float64` / `Bool1` values into owned `PyObject*`s.
3. **Physical Frame Chain Construction on `tstate->datastack_top`:**
   - Rewrites `root_frame` (`F0`) in place to match `F0`'s `FrameState` (its `localsplus` locals + pre-call operand
     stack, `instr_ptr` set to `F0`'s `CALL` instruction).
   - For each inlined frame `F1 ... Fk`, calls `paal_frame_push` on `tstate->datastack_top` linking
     `frame_i->previous = frame_{i-1}`, populates `localsplus` with properly owned/tagged `_PyStackRef`s, sets
     `stackpointer`, and sets `instr_ptr`:
     - For `F1 ... F_{k-1}` (enclosing inlined callers waiting on a sub-call), `instr_ptr` points at their `CALL`
       instruction (ready to receive the callee's return value or unwind an exception!).
     - For `Fk` (the innermost frame where the guard failed), `instr_ptr` points at `Fk`'s exact `bc_offset` so `ceval`
       executes that instruction generically!
4. **Resumption Loop in `_rt`:**
   - Evaluates `Fk` via `_PyEval_EvalFrameDefault(tstate, frame_k, throwflag)`.
   - As each reconstructed frame `Fi` ($i = k \dots 1$) returns a `PyObject*` result (or `NULL` on exception):
     - On normal return: pushes `Steal(result)` onto `frame_{i-1}`'s operand stack, advances `frame_{i-1}->instr_ptr`
       past its `CALL` instruction (including cache words!), and evaluates `frame_{i-1}` via `_PyEval_EvalFrameDefault`!
     - On `NULL` (exception): evaluates `frame_{i-1}` with `throwflag = 1` (or routes into `ceval`'s unwind path so
       `except`/`finally`/`with` handlers and tracebacks in `F_{i-1} ... F0` run identically to pure `ceval`!).
   - Returns `F0`'s final `PyObject*` (or `NULL`) to `F0`'s caller.

**Why This Design Is Foundational:**
- Side effects executed in `F1 ... Fk` prior to the failing guard are **never re-executed**.
- Tracebacks, `sys._getframe()`, PEP 667 `f_locals`, and `except`/`finally` blocks across any depth of inlined frames
  behave **identically** to the interpreter!
- If an inlined body contains an *un-inlined* call on a warm branch, `hir` has two clean options without ever paying
  frame costs on non-calling paths: either treat that branch as a lazy frame-materialization point around the call, or
  keep call-heavy bodies non-inlined and invoke them via the fast ~60-instruction Direct JIT Entry (§9.3).

---

### 8. Watchpoint-Driven Assumptions Over Runtime Version Polling

HotSpot's Class Hierarchy Analysis (CHA) and V8's Protector/PropertyCell dependencies follow one rule: **do not emit
runtime loads and branches to check invariants that only change once in a blue moon—compile assuming they hold, and
invalidate the compiled code if they ever change.**

CPython 3.14 provides three built-in watcher hooks in the public C API (`PyDict_AddWatcher`, `PyType_AddWatcher`,
`PyFunction_AddWatcher`). `paal` already proved `PyDict_AddWatcher` in `docs/55`; `paal/hir` makes watchers a unified
**`AssumptionRegistry`** in `_rt`:

1. **Type Assumptions (`PyType_AddWatcher`):**
   - When compiling against a known `PyTypeObject* T` at `tp_version_tag == V`, the compile registers an assumption
     `TypeUnmodified(T, V)` -> `CompiledUnit`.
   - **What disappears from emitted code:** Every `movabs $T+400, %rcx; movl (%rcx), %ecx; cmpl $V, %ecx; jnz deopt`!
     - On a `__slots__` instance or builtin type: checking `Py_TYPE(x) == T` (one load + compare) pins the entire MRO,
       every slot offset, every method function pointer, and every property getter!
     - On an ordinary managed-dict class: checking `Py_TYPE(x) == T` pins the MRO and descriptors; reading an instance
       attribute needs only `InlineValues(x)->valid` + non-null slot load; calling a method needs only
       `InlineValues(x)->valid` + `T->ht_cached_keys->dk_version == KV` (because adding a new instance key updates
       `ht_cached_keys` without calling `PyType_Modified`).
2. **Function Assumptions (`PyFunction_AddWatcher`):**
   - Watching a pinned `PyFunctionObject* F` covers `PY_FUNCTION_EVENT_MODIFY_CODE`, `MODIFY_DEFAULTS`,
     `MODIFY_KWDEFAULTS`, `MODIFY_QUALNAME`, and `DESTROY` (and we check `vectorcall` identity).
   - **What disappears from emitted code:** Per-call guards on `F->__code__`, `F->__defaults__` tuple identity/length,
     `F->__globals__`, and `F->__builtins__`! A call or inline splice of a watched module-level function has **zero**
     guards when loaded from a watched global!
3. **Dict Assumptions (`PyDict_AddWatcher`):**
   - Module `globals` and `builtins` entries that resolve to functions, classes, or constants become **zero-load
     compile-time constants** (`KnownConst`) in HIR! If `check` or `Item` or `len` is rebound in `globals`/`builtins`,
     the dict watcher invalidates the `CompiledUnit`! (Mutating globals—like a module-level counter—fall back after a
     small mutation count to a watched/versioned cell, just as `docs/55` does, so global counters never cause
     recompilation churn.)

#### 8.1 Free-Threaded Concurrency & Safe Invalidation Without Code Patching

Self-modifying machine code (patching `jmp` instructions across running threads on arm64/amd64) requires cross-core
I-cache synchronization (`sys_icache_invalidate` / IPI barriers) and is hazardous under free-threading. Instead, each
`CompiledUnit` has one cache-aligned header word `uint32_t invalidated` in `_rt`:
- When any `Type`, `Function`, or `Dict` watcher callback fires:
  1. It atomically sets `unit->invalidated = 1` (release store), clears `code_state->jit_entry`, resets
     `func->vectorcall` back to `_PyFunction_Vectorcall`, and schedules an asynchronous recompile if the function stays
     hot.
  2. Watcher callbacks in CPython fire synchronously *inside* `PyType_Modified` / dict critical sections / function
     setters before returning to Python.
- In generated `hir` code:
  - **At function entry:** `CheckUnitValid` (`cmpb $0, unit->invalidated; jnz deopt_entry`)—1 byte load from a hot line
    that also holds the unit's constant/stub table!
  - **After any un-inlined call and on loop backedges:** Fold `unit->invalidated` into the post-call / backedge check
    (or share one word combining `unit->invalidated` with the instrumentation check!). Thus even a thread spinning
    inside a long loop when another thread monkeypatches a class sees the invalidation at the very next call return or
    backedge and cleanly deopts via its `FrameState`!

---

### 9. Middle-End Optimization Passes & Backend Synergy

Because `hir` is pure Python and small (~150–300 lines per pass), passes stay modular, stateless, and independently
unit-testable:

#### 9.1 Pass Pipeline

1. **`inlining` (Profile-Guided HIR Splicing):**
   - Driven by snapshot inline caches + call-site targets, prioritized by call depth and estimated HIR node size.
   - Handles monomorphic calls, 2–3 way polymorphic inline-cache (PIC) diamonds (`if type == A: <body A> elif type == B:
     <body B> else: deopt/call`), property getters/setters, `__call__` instances, and `__init__` constructors.
2. **`canonicalizing` & `propagating` (SCCP + Type Narrowing):**
   - Constant folding, `Box(Unbox(x)) -> x`, `Unbox(Box(v)) -> v`, `Phi` simplification, dead branch pruning, and sparse
     conditional type/constant propagation over the `HirType` lattice.
3. **`guardelim` (Dominator-Tree Guard & Load CSE):**
   - Walks the dominator tree maintaining scoped hash tables of proven predicates (`IsType(v, T)`,
     `InlineValuesValid(v)`, `KeysVersion(T, kv)`, `IsCompactInt(v)`, `NotNull(v)`) and available non-clobbered
     field loads (`LoadType(v)`, `LoadTupleItem(v, i)`, `LoadInlineValue(v, off)` invalidated only by `WRITES_*` or
     `CALLS_PYTHON`).
   - Directly eliminates the 3× duplicate `Item` checks in `sum_totals` and forwards `self.x` across consecutive reads!
4. **`loops` (Loop Versioning & LICM):**
   - Identifies natural loops, inserts explicit preheader blocks, hoists `CheckUnitValid` / invariant `Guard`s /
     `LoadWatchedGlobal`s / `FOR_ITER` iterator type & ownership checks (`list_iterator`, unique local refcount, list
     shared/owned check) into the preheader.
   - When the loop body has no `WRITES_SEQ_ITEMS` or `CALLS_PYTHON`, hoists `list->ob_item` and `list->ob_size` into the
     preheader as well, turning Python `for x in xs:` into a bare C pointer/index loop!
5. **`escaping` (Partial Escape Analysis & Allocation Sinking):**
   - Tracks allocations (`AllocObject(cls)`, `BuildTuple`, non-escaping `BuildList`/`BuildSlice`, bound methods, and
     `*args` call tuples).
   - Along paths where the allocation does not escape, keeps it as a `VirtualObj` whose fields are SSA `Value`s;
     `LoadField` reads the current SSA `Value` directly (even unboxed `Int64`/`Float64`!), and `StoreField` updates the
     virtual field map.
   - If the object escapes on a cold branch, return, un-inlined call, or `FrameState` deopt, sinks `tp_alloc` + field
     initialization onto that specific edge (Stadler et al., Graal PEA). Subsumes all four phases of `docs/46` cleanly!
6. **`refcounting` (PEP 703 Refcount Elision & Zero-RC Primitive Unboxing):**
   - **Dominating-Owner Borrow Subsumption:** Arguments in the caller's live frame, watched globals/constants, and
     objects proven uniquely owned in an unmutated local dominate interior uses; interior `IncRef`/`DecRef` pairs on
     them are elided completely.
   - **Pair Cancellation & Cold Sinking:** Adjacent or block-spanning `IncRef(v)` / `DecRef(v)` pairs with no
     intervening deallocating escapes cancel out; remaining `DecRef`s sink out of hot paths where legal.
   - **Zero-RC Static Small-Int Unboxing:** CPython 3.14 stores `[-5, 257)` in a contiguous static `PyLongObject` array
     (`_Py_small_ints`, stride 48 bytes). For any attribute/sequence load expected to be `CompactInt`, a single unsigned
     range check `(uintptr_t)ptr - SMALL_INTS_BASE < 262 * 48` proves **exact `int` + compact + immortal** and extracts
     the integer value `(ptr - SMALL_INTS_ZERO) / 48` with **zero dereferences of `ptr` and zero refcount operations**!
   - **Zero-RC Thread-Local Heap Unboxing:** When a heap `PyLong*` or `PyFloat*` `ptr` is loaded solely to unbox its
     numeric value (does not escape as a `PyObject*`) with zero safepoints before unboxing completes: under PEP 703
     (`pycore_object.h:_Py_TryIncrefFast`), all `PyObject` pages are QSBR-managed by mimalloc and freeing clears
     `ob_tid`. Thus if `ptr->ob_ref_local == IMMORTAL` or `(ptr->ob_tid == tid && ptr->ob_ref_local != 0)`, `ptr` is
     alive and owned by *this* thread right now and cannot be freed during the next 3 safepoint-free ALU instructions—so
     we read `lv_tag`/`ob_digit[0]` (or `ob_fval`) **with zero `ob_ref_local++` / `ob_ref_local--` stores**, falling
     back to `_Py_TryIncrefCompare` + `Py_DECREF` *only* when `ptr->ob_tid != tid`!

#### 9.2 What `sum_totals` Compiles To Under `paal/hir`

Applying Passes 1–6 + Watchers to our earlier `sum_totals` example:
- **Preheader (runs once):** Check `xs` is `list` (owned/shared), load `items = xs->ob_item` and `n = xs->ob_size`,
  `idx = 0`, `s = 0`. (`Item` and `Item.total` are watched—zero `tp_version_tag` loads!)
- **Hot Loop Body (per element):**
  1. `cmp idx, n; jae exit`
  2. `x = items[idx]; test x, x; jz deopt`
  3. `cmp Py_TYPE(x), &Item_Type; jne deopt`
  4. `cmpb InlineValues(x)->valid, 0; je deopt` (checked **once** for `x`, shared by `.total`, `.qty`, `.price`!)
  5. `cmp Item->ht_cached_keys->dk_version, KV; jne deopt` (hoisted to preheader! Neither `qty * price` nor `s +=` can
     mutate `ht_cached_keys`!)
  6. Load `q_ptr = *(x + 40)` and `p_ptr = *(x + 48)`; fast-path small-int range unbox (or thread-local zero-RC unbox)
     into `%rcx`, `%rdx`!
  7. `imul %rdx, %rcx; jo deopt` -> `add %rcx, %r15; jo deopt` (hardware `jo` or compact bound check; **zero**
     `PyLong_FromSsize_t` calls, **zero** `Py_DECREF`s!)
  8. `inc idx; check periodic countdown; jmp loop`
- **Loop Exit:** Single `PyLong_FromSsize_t(s)` and `ret`.

From ~180 instructions + 2 C allocator calls + 4 refcount diamonds + 3 duplicate shape guards per element down to **~20
instructions, 0 calls, 0 allocations, and 0 refcount writes**.

#### 9.3 Three Targeted Backend & Call-Path Improvements (`pyqbe` + `_rt`)

1. **Cold-Call Register-Preserving Thunks (`preserve_most` / `coldcc`):**
   `docs/67` showed that 78% of static calls in optimized functions sit in `.cold` blocks (`Py_DecRef`, `Py_IncRef`,
   `try_incref_compare`), yet because they rejoin the hot path, QBE's `spill.py`/`rega.py` treats them as clobbering all
   9 SysV caller-saved GPRs—leaving only 5 callee-saved GPRs (`rbx, r12–r15`) for the entire hot loop!
   - **Fix:** Emit tiny per-helper assembly trampolines in the code arena that save/restore all non-return caller-saved
     GPRs/XMMs around slow-path C helpers, and add an opt-in `preserve_most` call marker on MIR/QBE `Call` instructions
     so `pyqbe`'s spiller and register allocator know those cold calls clobber *zero* non-argument registers. Hot loops
     immediately gain **8 additional registers** (5 -> 13 GPRs) with zero impact on existing QBE tests.
2. **Arena-Local Jump Stubs (`call rel32` / `bl`) & Overflow Branches:**
   Place a compact jump/constant stub header in each 2 MB huge-page `CodeMemory` chunk (`codememory.cc`). Every helper
   call and known JIT-to-JIT call inside the chunk becomes a 5-byte PC-relative `call rel32` (amd64) or 4-byte `bl`
   (arm64) instead of `movabs $imm64, %rax; call *%rax`, saving 8–12 bytes per call site and eliminating indirect-call
   BTB mispredicts.
3. **Megamorphic Call Site Cache:**
   For call sites with >3 receiver types (`marshal` field marshalers, `sql_render` visitor dispatch, pipeline handlers),
   emit a fast 2-word direct-mapped cache probe `(receiver_type, site_selector) -> (callable, direct_jit_entry)` so
   megamorphic virtual dispatch skips MRO lookup, bound-method allocation, and `PyObject_Vectorcall`.

---

### 10. Coexistence Contract & `CODESTYLE.md` Package Layout

#### 10.1 Coexistence With `paal/baseline` and `paal/rote`

- **Zero Disruption to Existing Engines:** `paal/baseline` and `paal/rote` are not refactored or altered in semantics.
  `paal.install()` (built-in two-tier) and `paal.install(engine='rote')` continue to use `_rt.install()`'s PEP 523
  `eval_frame` hook and pass their entire test, fuzz, and 111-module CPython `soak` suites unchanged.
- **Session-Level Exclusivity:** `paal/hir` (`paal.install(engine='hir')`) does *not* need to be simultaneously active
  in the same live session as `baseline` or `rote`. `paal/engines.py` and `paal/api.py` gain a clean optional session
  protocol (`SessionEngine`: `install(...)`, `shutdown()`, `is_compiled(code)`, `get_code_state(code)`,
  `get_compiled_metadata(code)`, `get_compile_failure(code)`) so `api.py` delegates session lifecycle directly to
  `HirEngine` when `engine='hir'`, leaving `_rt`'s PEP 523 hook uninstalled. Switching engines between sequential test
  sessions in one process (e.g., `pytest`) cleanly tears down `HirEngine`'s `sys.monitoring` tool, watchers, and
  `vectorcall` pointers on `shutdown()`.
- **Shared Layer Additions Are Strictly Additive:**
  - `paal/_rt/`: watcher registries (`Type`, `Function`, `Dict`), `sys.monitoring` `PY_START` hotness counter,
    `paal_hir_vectorcall` + direct-entry glue, multi-frame deopt reconstructor, and arena stub helpers.
  - `paal/pyqbe/` & `paal/mir/`: opt-in `preserve_most` call attribute and PC-relative arena symbol calls.
  - `paal/rote/dsl.py` & `paal/rote/snapshot.py`: imported read-only by `hir`'s profile reader (or factored cleanly if
    needed without changing `rote`'s API).

#### 10.2 Proposed `paal/hir/` Package Layout (`CODESTYLE.md` Compliant)

Following `CODESTYLE.md` strictly—small stateless/focused files (~100–300 LOC target), nested subpackages with
inward-pointing hexagonal dependencies, lowercase single-word/squashed noun/gerund module names (zero underscores except
`test_*`), `@dc.dataclass(frozen=True)`, `paal.utils.abstract.Abstract` interfaces, `check` assertions, relative imports
only, one import per line, and constructor-injected services/passes:

```text
paal/hir/
  __init__.py
  README.md
  ir/                        # Innermost circle: pure data structures, types, invariants (knows nothing of _rt or mir)
    __init__.py
    types.py                 # HirType lattice, Rep enum, lattice meet/join
    effects.py               # Effect flags and alias/clobber queries
    values.py                # Value, Const, Phi, Instruction base classes
    ops.py                   # Typed HIR instruction dataclasses (guards, loads/stores, arith, boxes, calls, RC)
    framestates.py           # FrameState, DeoptAction, VirtualObj state snapshots
    graphs.py                # BasicBlock, HirGraph, RPO/dominator-tree utilities
    printing.py              # Canonical human-readable HIR text formatter (for golden tests and PAAL_DIAG dumps)
    verifying.py             # SSA dominance, representation-type, FrameState-liveness, and effect verifier
  profiles/                  # Profile & assumption abstractions (depends only on ir/ and bytecode metadata)
    __init__.py
    assumptions.py           # Assumption dataclasses (TypeUnmodified, FunctionUnmodified, GlobalConst)
    snapshots.py             # SiteProfile records and CPython adaptive-cache reader adapter
  lifting/                   # Bytecode -> HIR abstract interpreter (depends on ir/, profiles/, opinfo)
    __init__.py
    decoding.py              # Canonical bytecode + exception-table CFG prep (reusing/adapting frontend decoding)
    ssa.py                   # Braun-style on-the-fly block-state sealing & Phi placement
    lifter.py                # BytecodeLifter: bytecode instructions + SiteProfile -> unoptimized HirGraph
  passes/                    # Pure HIR -> HIR transformations (each an Abstract Pass; depends only on ir/, profiles/)
    __init__.py
    base.py                  # Pass interface (Abstract) and PassPipeline runner (runs verifying after passes in debug)
    inlining.py              # Profile-guided HIR graph splicer + FrameState parent chaining + PIC diamonds
    canonicalizing.py        # Local algebraic identities, Box/Unbox cancellation, dead-code/phi cleanup
    propagating.py           # Sparse conditional constant & HirType propagation
    guardelim.py             # Dominator-tree redundant guard elimination & effect-aware field-load CSE
    loops.py                 # Natural-loop detection, preheader insertion, loop versioning, and LICM
    escaping.py              # Partial Escape Analysis (VirtualObj tracking, scalar replacement, edge sinking)
    refcounting.py           # PEP 703 borrow subsumption, IncRef/DecRef cancellation, zero-RC primitive unbox
  lowering/                  # HIR -> MIR + Deopt/Metadata tables (outer adapter to mir/, cpy/, pyqbe/)
    __init__.py
    deopting.py              # DeoptDescriptor encoding (FrameState chains -> register/spill slot maps)
    thunks.py                # Cold-call preserve_most stub & arena call-target management
    mirlowering.py           # HirToMirLowerer: lowers optimized HirGraph to mir.Function + DeoptTable
  runtime/                   # Outermost circle: live CPython/_rt integration, watchers, queues, Engine entrypoint
    __init__.py
    watching.py              # Live AssumptionRegistry wiring PyType / PyFunction / PyDict watchers to CompiledUnits
    monitoring.py            # sys.monitoring PY_START hotness counter & tool lifecycle
    compiling.py             # HirCompiler service (orchestrates snapshot -> lift -> passes -> lower -> assemble)
    units.py                 # CompiledUnit lifecycle, invalidation, deopt storm site tracking, vectorcall attachment
    engine.py                # HirEngine implementing SessionEngine for paal.install(engine='hir')
  tests/                     # Unit, golden-HIR, verifier, multi-frame deopt, fuzz, cross-arch, and soak tests
    __init__.py
    test_ir.py
    test_lifting.py
    test_inlining.py
    test_passes.py
    test_deopting.py
    test_watching.py
    test_lowering.py
    test_engine.py
    test_fuzz.py
```

**Dependency Rule Check:**
- `ir/` imports nothing from `_rt`, `mir`, `pyqbe`, `baseline`, or `rote`—so HIR graphs and passes can be constructed,
  transformed, printed, verified, and golden-tested in pure Python in milliseconds without compiling or attaching
  native code.
- `passes/` transforms `HirGraph -> HirGraph`, with `verifying.verify(graph)` able to run after every single pass in
  tests to catch SSA, type, representation, or `FrameState` bugs at the exact pass that introduced them (preventing
  `docs/51`-style three-layer-deep miscompile hunts).
- `runtime/` is the only subpackage that touches live interpreter hooks, `sys.monitoring`, watchers, and `vectorcall`.

---

### 11. Phased Implementation Roadmap

Each milestone produces a working, end-to-end testable slice without breaking `baseline` or `rote`:

- **M0 — Engine Seam & Hookless Skeleton:**
  Extend `paal/engines.py` / `paal/api.py` with `SessionEngine`; implement `_rt` `vectorcall` trampoline,
  `sys.monitoring` `PY_START` + `DISABLE` hotness trigger, and single-frame deopt reconstruction; build minimal `ir/`,
  `verifying.py`, `lifting/`, and `lowering/` for straight-line + branch/loop functions. Prove
  `paal.install(engine='hir')` runs with `interp->eval_frame == NULL` and zero overhead on uncompiled code.
- **M1 — Full Bytecode Conformance via Generic HIR Leaves:**
  Wire `opinfo` generic fallback operations, exception-table edges (`RaiseIntoHandler`), closures, comprehensions,
  `with`, and generators into `lifting/` + `deopting.py`. Gate: `pytest paal/tests --engine hir` and the quick 24-module
  CPython `soak` pass *before* turning on aggressive optimizations, establishing a rock-solid correctness floor.
- **M2 — Inline-Cache Profile Ingestion & Watchpoint Assumptions:**
  Wire `snapshots.py` (reading CPython's adaptive caches) + `watching.py` (`PyType_AddWatcher`, `PyFunction_AddWatcher`,
  `PyDict_AddWatcher`) + `UnitValid` invalidation. Emit guarded `HirType`/shape/global/method/attribute HIR nodes with
  zero `tp_version_tag` polling on watched types and zero runtime dict checks on watched globals.
- **M3 — General HIR Inliner + Multi-Frame Lazy Deoptimization:**
  Implement `_rt` multi-frame stack reconstruction (`hir_materialize_deopt`) and `passes/inlining.py` (chained
  `FrameState`s, monomorphic + PIC diamonds, properties, `__call__`, `__init__`, **no purity restriction**).
  Differential fuzz deep side-effecting call trees across mid-callee guard misses and exceptions.
- **M4 — Core Optimizing Passes (`canonicalizing`, `propagating`, `guardelim`, `loops`, `refcounting`):**
  Turn on `Box`/`Unbox` cancellation across blocks/phis/returns, dominator guard & field-load CSE, `FOR_ITER` preheader
  hoisting (LICM), borrow subsumption, and zero-RC static small-int / thread-local heap unboxing. Gate: inspect emitted
  assembly on `sum_totals` and verify zero `PyLong_FromSsize_t` calls, zero interior `Py_DECREF`s, hoisted iterator
  guards, and a single shape check on `x`.
- **M5 — Partial Escape Analysis (`escaping.py`):**
  Virtualize non-escaping instances, tuples, bound methods, and `*args` call tuples; sink materializations to escaping
  and deopt edges. Verify zero allocations on `ray_dc` / `ray_nt` / handler-ref patterns.
- **M6 — Backend & Call-Boundary Polish (`preserve_most` Thunks, Arena `call rel32`, Direct Entry, Megamorphic IC):**
  Add cold-call GPR-preserving trampolines in `pyqbe`/`codememory`, PC-relative arena direct calls, the dual JIT-to-JIT
  register/callee-frame entrypoint for non-inlined calls, and the megamorphic dispatch table.
- **M7 — Full Soak & Real-Workload Benchmarking:**
  Run the full 111-module CPython `soak --engine hir`, wide multi-threaded chaos fuzzing, and head-to-head instruction,
  `perf`, and wall-clock comparisons against PGO+LTO `ceval`, `rote`, and `baseline` across `bench all` and
  `bench real`.
