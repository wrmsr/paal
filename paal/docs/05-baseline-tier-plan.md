# Baseline Tier Plan: a generated, IR-owned unrolled interpreter targeting QBE

Status: implementation plan, awaiting review
Builds on: [00-free-threaded-jit-design](00-free-threaded-jit-design.md), [01-jit-initial-repo-plan](01-jit-initial-repo-plan.md)
Target runtime: CPython 3.14.5 **free-threaded** (`3.14.5t`), one pinned version, one ABI
Initial arch: Linux/macOS arm64 (amd64 is a pyqbe target flip, not new lowering code)

## 1. What this tier is

A HotSpot-C1-analog **baseline**: take an ordinary CPython code object and emit a 1:1, un-specialized, "unrolled interpreter" translation of its bytecode — but with the opcode semantics **lifted into our own IR**, not hidden behind opaque per-op C handlers. The operand stack machine is something we *own* and can make evaporate; the only things we call out to are irreducible runtime leaves (e.g. `_PyEval_BinaryOps[oparg]`) and a small fixed set of refcount/stackref primitive shims.

This tier is explicitly **not fast**. It is the platform onto which profiling, an optimizing tier, refcount-reduction, and guarded specialization will later be woven. Its value is correctness, coverage, and being the substrate for everything above it.

It also re-states the existing `def f(a,b): return a+b` / `def g(): return C` end-to-end proof — but generalized (no hardcoded bytecode sequence) and routed through QBE instead of the hand-rolled `paal/arch/*lowering.py`.

### Design philosophy: dumbest point on each axis, explicit seams

Every interesting choice is a **pluggable lowering strategy**, and v1 picks the dumbest point on each axis while making the seam first-class:

| Axis | Dumb (v1 default) | Smart (later, pluggable) |
|---|---|---|
| **Operand stack** | eager — materialize in `frame->localsplus` every step | evaporate into IR temps (regalloc'd) |
| **Primitives** (stackref/refcount) | call a shared `_rt` shim | inline as IR |
| **Leaves** (op semantics) | call the CPython C-API | hoist into guarded jitted IR |

v1 = (eager, shim, call) across the board. The "smart" column is named, seamed, and **not built**.

### Non-goals (named, deliberately deferred)

Speed; the optimizing tier; the HIR/SSA layer and HIR↔MIR interplay; refcount-traffic elimination (we emit 1:1 with `bytecodes.c`); operand-stack evaporation; specialization/quickening (we ignore CPython's, see §3); branches/CFG beyond a seam; exceptions, `CALL`, generators, `async`; instrumentation/tracing support (we **refuse**, see §3); amd64 (target flip); non-free-threaded builds (we are free-threaded-only, on purpose — PEP 703 refcounting is in play from day one so we never bank on it being an easy bolt-on).

## 2. Pipeline

```
code object
  │  ── AOT (checked-in, regenerated from bytecodes.c via pyops) ──────────────┐
  │                                                          OpInfo table       │
  ▼                                                       (declarative data)    │
[front-end]   decode canonical bytecode, fold EXTENDED_ARG, refuse checks,      │
              static stack-depth abstract interp (straight-line for v1)         │
  ▼                                                                             │
[recipe bind] per instruction → OpInfo.recipe  ◄────────────────────────────────┘
  ▼
[lowering]    recipe (Intrinsic nodes) → MIR, in eager-localsplus mode
  ▼
[MIR]         our QBE-mirror IR (Java-style node hierarchy) ── renders to ──► QBE text
  ▼
[pyqbe]       QBE text → arm64 asm   (pyqbe dir untouched)
  ▼
[pyasm]       asm → bytes
  ▼
[_rt]         CodeMemory (mmap+exec) + attach via PEP 523 eval-frame hook
```

AOT vs JIT split: only the **OpInfo table** is generated ahead of time (a build step). Everything else runs at compile time. We deliberately reuse, untouched, the parts that already work: the `_rt` eval-frame hook, `CodeMemory`, `attach_code`, and the PEP 523 install machinery.

## 3. Correctness rules (fail closed)

- **Compile from canonical bytecode.** Specialization only rewrites the *adaptive* copy + inline caches; `dis`/`co_code` give the generic family-head form, which is semantically ground truth and what specialized ops deopt back to. We never read the adaptive array or touch caches, so quickening cannot taint us. We *do* fold `EXTENDED_ARG`.
- **Refuse if instrumented/traced.** The real "this isn't vanilla bytecode" hazard is `sys.monitoring`/`settrace` swapping in `INSTRUMENTED_*` ops. We do not implement the monitoring protocol, so we detect active instrumentation/tracing on a code object and refuse to compile (fall back to the interpreter). Transparent debuggability via safe fallback is a far-future aspiration; punt indefinitely.
- **Refuse on anything unsupported.** Unknown opcode, non-trivial exception table, oparg/stack shapes we don't model, or an **ABI-fingerprint mismatch** between the running interpreter and the `_rt` we built against → refuse, don't attach. (Deopt-to-interpreter mid-function is post-v1; v1 refuses whole code objects, like today's strict matcher.)
- **GC safety (PEP 703).** Under free-threading the GC can run at any allocation point while our frame is live. Every `_PyStackRef` on the operand stack must be discoverable by the collector at each such point. **Eager-localsplus mode satisfies this by construction**: stack values live in `frame->localsplus` and we keep `frame->stackpointer` synced before any allocating leaf call. (This is the `SYNC_SP` discipline, and it is a real invariant the *evaporated* mode will have to re-establish with explicit safepoint spills — another reason eager is the v1 default.)

## 4. The OpInfo table (the heart — expect heavy iteration)

A single source of truth, in *our* representation, for what each bytecode does — purely declarative data, never opaque code.

### 4.1 Shapes

`OpInfo` is a frozen, kw-only dataclass bundling our hand-authored recipe with facts pulled from pyops:

```python
@dc.dataclass(frozen=True, kw_only=True)
class OpInfo:
    name: str                       # 'BINARY_OP'
    inputs: tuple[StackSlot, ...]    # from pyops stack effect (names/types)
    outputs: tuple[StackSlot, ...]
    oparg: bool                      # pyops property
    pure: bool                       # pyops property
    may_error: bool
    terminator: bool                 # RETURN_VALUE etc. — owned by the lowerer, not a recipe
    recipe: tuple[Intrinsic, ...]    # our op-semantics IR (empty for terminators/structural)
    # ... a curated subset of pyops Properties, as needed
```

The **recipe** is a tuple of `Intrinsic` nodes — a **type-based hierarchy** (your preferred style, not a `kind`-enum + squishy args), each a data-only frozen dataclass:

```python
class Intrinsic: ...                 # base
class LoadLocal(Intrinsic):  src: OpargExpr;  out: str
class Borrow(Intrinsic):     ref: str;  out: str        # PyStackRef_Borrow
class Dup(Intrinsic):        ref: str;  out: str        # PyStackRef_DUP
class New(Intrinsic):        obj: str;  out: str        # PyStackRef_FromPyObjectNew
class Steal(Intrinsic):      obj: str;  out: str        # PyStackRef_FromPyObjectSteal
class Close(Intrinsic):      ref: str                   # PyStackRef_CLOSE/XCLOSE
class AsObjectBorrow(Intrinsic): ref: str;  out: str    # PyStackRef_AsPyObjectBorrow
class IsNull(Intrinsic):     ref: str;  out: str
class FrameConst(Intrinsic): idx: OpargExpr;  out: str  # GETITEM(co_consts, oparg) -> borrowed obj
class LeafCall(Intrinsic):   sym: str;  args: tuple[str, ...];  out: str | None
class LeafCallTable(Intrinsic): table: str; idx: OpargExpr; args: tuple[str, ...]; out: str
class ErrorIf(Intrinsic):    cond: str
# OpargExpr hierarchy: Oparg / OpargHi (>>4) / OpargLo (&15)
```

Recipes are declarative: constructor calls only, no logic, JSON-able with a type tag. The whole generated module is **one** `OP_INFOS` list; sub-views are derived at boot (`PURE_OP_INFOS = [oi for oi in OP_INFOS if oi.pure]`), never code-generated individually.

### 4.2 The v1 recipes (1:1 with `bytecodes.c`)

```
LOAD_FAST                       (-- value):  value = Dup(LoadLocal(Oparg))
LOAD_FAST_BORROW                (-- value):  value = Borrow(LoadLocal(Oparg))
LOAD_FAST_BORROW_LOAD_FAST_BORROW (-- v1,v2): v1 = Borrow(LoadLocal(OpargHi))
                                              v2 = Borrow(LoadLocal(OpargLo))
LOAD_CONST                      (-- value):  obj = FrameConst(Oparg); value = New(obj)
LOAD_SMALL_INT                  (-- value):  obj = LeafCall(paal_small_int, Oparg); value = New(obj)
BINARY_OP            (lhs, rhs -- res):  lo  = AsObjectBorrow(lhs)
                                         ro  = AsObjectBorrow(rhs)
                                         r_o = LeafCallTable(_PyEval_BinaryOps, Oparg, lo, ro)
                                         ErrorIf(IsNull(r_o))
                                         res = Steal(r_o)
                                         Close(lhs); Close(rhs)          # DECREF_INPUTS
RETURN_VALUE         (retval --):        terminator (owned by lowerer): return Steal(retval) as owned obj
RESUME                          (--):    r = LeafCall(paal_resume_check, tstate, frame); ErrorIf(r != 0)
```

`RESUME` is the one soft spot: its real body is the eval-breaker/periodic check. v1 wraps that in one leaf shim; if it complicates bring-up it degrades to a no-op with a `TODO` (acceptable for short straight-line functions, matching today's PoC which skips `RESUME`).

### 4.3 Codegen

A build-time script (`make gen-opinfo`) that:
1. runs `pyops.analyze_files(['pyops/csrc/bytecodes.c'])` (pyops used purely as a **read-only oracle** — we never grow it or emit in its style),
2. reads our hand-authored recipes,
3. **validates** each recipe against the DSL (recipe's implied stack effect/oparg use must match pyops' `uop.stack`/properties — fail the build on drift),
4. emits a checked-in, mypy-checked, glanceable `_op_infos.py` of pure `OpInfo(...)` instantiations + the single `OP_INFOS` list.

Checked in (so we read it in an editor and mypy covers it) with a regen target (so it tracks `bytecodes.c`). No text parsing at runtime.

## 5. Front-end (greenfield in paal, cribbing pyssa)

New code in paal, taking the correct-and-tested logic from pyssa's decoder / exception-table parser but in our style (pyssa's `HirOp` is the `kind`-enum form being refactored away; we don't adopt it).

- **Decode** the canonical bytecode into instructions, folding `EXTENDED_ARG`, carrying offsets.
- **Refuse checks** (§3): instrumentation/tracing, unsupported ops, exception-table entries, ABI fingerprint.
- **Stack-depth abstract interp.** v1 is straight-line, so operand-stack depth at each instruction is statically known → operand-stack slot *N* is a **fixed** `localsplus[nlocalsplus + N]` offset; no runtime sp arithmetic needed inside the function (we only keep `frame->stackpointer` synced at GC-safe points and return). The general branchy case (block-boundary stack-height agreement, à la pyssa's fixpoint) is a **named seam**, not built.
- **Block structure**: a minimal seam now (single straight-line block for v1); real CFG later.

## 6. Recipe → MIR lowering (eager mode)

Walk instructions; per instruction, bind its `OpInfo.recipe` and lower each `Intrinsic` to MIR. Operand-stack pushes/pops in eager mode are loads/stores to the fixed `localsplus` stack offsets. Intrinsic lowering:

- `LoadLocal(oparg)` → MIR load `_PyStackRef` from `localsplus[idx]`.
- `Borrow/Dup/New/Steal/Close/AsObjectBorrow/IsNull` → MIR `call $paal_sr_*` (shims, §7).
- `FrameConst(idx)` → MIR `call $paal_frame_const(frame, idx)`.
- `LeafCall(sym,args)` / `LeafCallTable(tbl,idx,args)` → load fnptr (direct symbol, or table base + index) and `call`.
- `ErrorIf(cond)` → MIR `jnz cond, @error, @next` (the `@error` block returns NULL — the PoC's `return_null` path; the C side raises).
- terminator `RETURN_VALUE` → convert the retval stackref to an owned `PyObject*` and MIR `ret`.

Before any **allocating leaf call**, sync `frame->stackpointer` (GC safety, §3). In eager mode this is cheap and natural.

## 7. `_rt` additions (C++)

- **Primitive shims** — a small *fixed, shared* set (NOT per-opcode), wrapping the inline CPython APIs we can't reference as symbols: `paal_sr_dup/borrow/new/steal/close/as_object_borrow/is_null`, and `paal_incref/decref`. These are leaves for the foreseeable future (free-threaded biased refcounting — `ob_ref_local`/`ob_ref_shared`/`ob_tid`, atomics, immortal checks — and `_PyStackRef`'s deferred bit are far too hairy to inline as a baby step; if we ever inline them it's a "coming of age" for the whole machinery). They are distinct from the rejected per-op-handler approach: the JIT owns the stack/control around them and *sees each as its own IR op*, so inlining/eliding later is a local change.
- **Leaf addresses** exposed (same mechanism as today's `get_helper_addrs`): `&_PyEval_BinaryOps` (indexed by oparg in IR), `paal_frame_const`, `paal_small_int`, `paal_resume_check`.
- **ABI fingerprint**: extend `get_build_info` with a compact fingerprint (key build flags + struct offsets) for the refuse-on-mismatch check.
- Decompose today's composite `binary_add` / `load_fast_newref` into these primitives + leaves; once the new tier is green, those composites can go.

## 8. MIR: the QBE-mirror IR builder

A new in-house module: a **type-based node hierarchy** (`class Inst; class Load(Inst); class Call(Inst); class Jnz(Inst); ...`, plus `Function`/`Block`/`Temp`/`Const`) that mirrors exactly as much of QBE's IL as v1 needs — load/store, integer add/sub (address math), direct & indirect `call`, `jnz`/`jmp`/`ret`, `l`/`w` types, integer constants. It **renders to QBE text** for now, consumed by the existing pyqbe stack. No parser.

This is the seam where pyqbe's coming IR-builder + direct-pyasm path will plug in; until then, text is the bridge and we **do not touch the pyqbe dir**. (Its C-translated `kind`-enum IR is slated for its own refactor; out of scope here.)

Illustrative QBE for the add body (eager, arm64-agnostic):

```
function l $jit(l %tstate, l %frame, l %cs) {
@start
    %l0   =l call $paal_sr_borrow(l %tstate, l %frame, w 0)   # LOAD_FAST_BORROW a  (sketch)
    %l1   =l call $paal_sr_borrow(l %tstate, l %frame, w 1)   # LOAD_FAST_BORROW b
    %lo   =l call $paal_sr_as_object_borrow(l %l0)
    %ro   =l call $paal_sr_as_object_borrow(l %l1)
    %tbl  =l loadl $_PyEval_BinaryOps
    %fn   =l ...                                              # tbl + oparg*8 ; load
    %ro_  =l call %fn(l %lo, l %ro)
    jnz   %ro_, @ok, @err
@ok
    %res  =l call $paal_sr_steal(l %ro_)
    ret   %res
@err
    ret   0
}
```

## 9. Orchestration & install

The new tier is a `CodeLowerer` (replacing the hardcoded plan-match + `arch/*lowering.py` path): front-end → refuse checks → recipe→MIR → QBE text → pyqbe(arm64) → pyasm → `CodeMemory` → `attach_code`. **Arch lives entirely in pyqbe's target selection** — no per-arch lowering code in this tier (amd64 = target flip). On any refuse condition, return a `CompileFailure` and leave the interpreter in place.

Once green, retire `paal/arch/arm64lowering.py` + `amd64lowering.py` (the pre-recipe hardcoded PoC). A "direct pyasm, no QBE" path could return later as an *alternative MIR backend* (consistent with the pluggable philosophy), but generalized via recipes, not the old hardcoding.

## 10. Testing

- **Existing e2e must still pass through the new pipeline**: the JIT-thread tests (`compiles_add`, `compiles_const_return`, `compiled_add_exception`) now exercise the general tier, not a hardcoded sequence — `f(1,2)==3`, `f('a','b')=='ab'`, `g()=='native'`, exception propagation — on arm64 (this host).
- **OpInfo validation**: codegen asserts every recipe matches pyops' stack effect/properties (drift = build failure).
- **Golden snapshots**: recipe→MIR and MIR→QBE-text for the handful (readable, diffable).
- **MIR round-trip**: feed generated QBE through pyqbe in-process to arm64 asm.
- **Differential**: results vs the interpreter over a corpus of tiny supported-shape functions.
- **Refuse paths**: instrumented/traced code, unsupported ops, exception tables → clean refusal + interpreter fallback.

## 11. Milestones

- **M0 — toolchain link.** Stand up the MIR builder + QBE-text render + pyqbe(arm64) + pyasm + `_rt` exec on a *hand-built* MIR function that calls a shim and returns. De-risks MIR→QBE→asm→run, analogous to the qemu proof for amd64.
- **M1 — OpInfo.** `Intrinsic` hierarchy + `OpInfo` + codegen (pyops-validated) for the handful; checked-in `_op_infos.py`.
- **M2 — front-end.** Canonical decode, EXTENDED_ARG, refuse checks, static-depth straight-line binding to recipes.
- **M3 — lowering + shims + wire-in.** Recipe→MIR (eager) + `_rt` primitive shims/leaf addresses; new `CodeLowerer`; the existing add/const-return e2e passes through the new tier on arm64. **This is the v1 done-line.**
- **M4 — cleanup.** Retire the hardcoded `arch/*lowering.py`; dev-log entry.

## 12. Named-but-not-built seams (the direction)

Operand-stack evaporation pass (likely the very first optimization); our HIR/SSA layer + HIR↔MIR interplay; branches/CFG + block-boundary stack agreement; deopt-to-interpreter; refcount-insertion/reduction (Cinder-HIR-informed); an auto-recognizer that derives recipes from the DSL body AST (replacing hand-authoring for regular ops); inlining primitive shims into IR; hoisting selected leaves (tuple/utf-8/dict ops) into guarded jitted IR, eventually via a paal-internal annotated-Python runtime; amd64 target flip; pyqbe IR-builder + direct-pyasm (no text).

## 13. Open questions / risks

- **`RESUME` depth** for v1 (real eval-breaker check vs no-op) — §4.2.
- Exact `_PyStackRef` shim surface and whether `is_null` is worth owning in IR (pure bit test) vs shimming.
- Exact `frame->stackpointer` sync symbol/discipline under 3.14.5t (verify against headers; `_PyFrame_GetLocalsArray`/`_PyFrame_GetCode` are already in use and confirmed).
- The recipe↔pyops validation contract (how strictly the hand recipe's implied effect is checked).
- Module layout within paal (provisional): `paal/mir/`, `paal/opinfo/`, `paal/baseline/` + `_rt` shims — names TBD during M0–M1.
