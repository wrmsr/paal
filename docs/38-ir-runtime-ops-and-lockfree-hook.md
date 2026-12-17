# 38 — the IR's first layer (runtime ops), and a lock-free eval-frame hook

Doc 37 set the course: make glue code the scoreboard, lift CPython's trivial helpers into paal's IR, start refcount
virtualization, and remove the fixed costs under every call. This covers the first stretch. The glue suite
(`python -m paal.tools.bench`, now the default suite) moved like this, as opto/ceval time (lower is better, <1.00×
beats the interpreter):

| workload    | doc 37 | + runtime ops | + lock-free hook |
|-------------|--------|---------------|------------------|
| attr_sum    | 3.92×  | 2.56×         | 2.65×            |
| method_sum  | 6.50×  | 5.09×         | 4.01×            |
| filter_map  | 9.62×  | 7.72×         | 6.33×            |
| slots_dot   | 3.64×  | 3.15×         | 2.67×            |
| bimorphic   | 4.67×  | 3.81×         | 3.12×            |
| dict_get    | 3.44×  | 2.66×         | 2.61×            |
| call_chain  | 4.51×  | 3.64×         | 2.27×            |

That is still well above 1.00×; the remaining costs are named at the end. The numeric suite (`bench numeric`) is a
regression check, and it improved too: poly_chain 0.30 → 0.07, counter_loop 0.17 → 0.06, method_loop 0.67 → 0.29.


## The IR gets a layer above the machine: runtime ops

MIR was a mirror of QBE IL. It now also has **macros** (`mir.nodes.Macro`): instructions with no QBE spelling, which
stand for an operation of the *runtime* rather than of the machine. They come in three families, defined in
`paal/cpy/ops.py`:

- **`_PyStackRef` primitives** (`SrBorrow`, `SrDup`, `SrNew`, `SrSteal`, `SrAsObjBorrow`, `SrAsObjSteal`, `SrClose`,
  `SrXClose`, and the null/None/True/False predicates).
- **Refcounts** (`Incref`, `Decref`).
- **Frame state** (`SetStackTop`, `SetInstrPtr`).

Each takes its operands explicitly; for example, anything that may touch a refcount takes the thread id. So a pass
sees every data dependency in the operand list.

The lowering emits these where it used to emit calls to `_rt` shims (`paal_sr_close`, `paal_set_stacktop`, ...). A
pipeline (`cpy.pipeline.legalize`) then does three things:

1. **Passes** over the ops (`cpy/passes.py`). This is the first step of refcount virtualization:
   - `tag_states` works out, statically, which stackrefs have their tag bit known set or known clear. A known-set
     (tagged) ref is borrowed, deferred or NULL; a known-clear ref is an owned object pointer.
   - `resolve_known_tags` drops the close of a known-borrowed ref, and turns a dup of one into a copy.
   - `drop_dead_frame_stores` removes stackpointer and instr_ptr stores that a later store overwrites with no observer
     in between. Only a call or a return can look at the frame. The eager baseline syncs the stackpointer at every
     instruction boundary; now only the syncs that precede a call, or end a block, survive.
2. **Expansion** (`cpy/expand.py`): each op written out in plain MIR against the exact 3.14.10t layout. This is paal's
   hand transcription of the inline functions it replaces. Where the tag is known, the tag test folds away. Slow
   paths call CPython's *exported* functions directly (`_Py_IncRef`, `_Py_DecRefShared`, `_Py_MergeZeroLocalRefcount`,
   `Py_IncRef`, `Py_DecRef`), not new shims.
3. **Render** to QBE text, as before. All three walls stay: paal → text → pyqbe → text → pyasm.

Every offset and constant comes from one new `_rt.get_object_layout()`: the free-threaded biased-refcount header
fields, the stackref tag encoding, the frame fields and the small-int array. `LOAD_SMALL_INT` and the bools are now
compile-time constants (tagged immortal stackrefs), not calls.

### Two values QBE can't compute, passed in

The inline Py_INCREF/Py_DECREF compare `ob_tid` with `_Py_ThreadId()`, which is the thread pointer. `frame->instr_ptr`
is relative to `_PyFrame_GetBytecode(frame)`, which reads the code's thread-local-bytecode array; another thread may
republish that array, so reading it needs an acquire load. QBE can do neither. Both are constant for a whole
invocation, so the eval-frame hook computes them and passes them in. Jitted entries are now `(tstate, frame, cs, tid,
bytecode)`, mirrored by `PaalJitEntry` in `rt.cc` and `cpy.builder.ENTRY_PARAMS`.

### Inline refcounts are the optimizing tier's

An inline Py_DECREF has three outcomes: immortal (nothing to do), owner thread (a local store, and a merge at zero),
or another thread (the shared path). That is about six blocks. pyqbe's cost is per block, so with every close inline,
`threading.Condition.wait` went from 89 blocks to 1323 and its compile time from 0.85 s to 4 s. With `threshold=1`,
the queue backed up past every test's compile wait.

So inline refcounting is a tier policy (`legalize(..., inline_refcounts=)`):

- **Opto tier** (hot code, worth the compile time): the fast paths inline.
- **Baseline** (whose job is to compile fast): every refcount op stays one call. That is the `_rt` shim when the tag
  is unknown, or `Py_IncRef`/`Py_DecRef` when it is known clear.

Everything else is inline in both tiers. The baseline now compiles *faster* than before (0.85 s → 0.49 s on that
function) and its code is 36% smaller.

### pyqbe: two scaling fixes, walls intact

Profiling pyqbe on the expanded IL found two passes that grow quadratically:

- **`amd64_isel` built a fresh `Num` object per temp per block.** Upstream does a cheap `memset` here. A `NumTable`
  now creates entries on first access and clears them per block. The output is byte-identical; pyqbe's 1352
  differential tests against C qbe pass.
- **SSA phi insertion rescans the whole function** for each temp that is used outside its defining block, unless the
  def is in the start block. For input that is already SSA, which paal's IL is by construction, that is quadratic.
  - The skip: a single definition whose block dominates every use cannot need a phi. The temp can't be live into any
    block of its def's dominance frontier.
  - Opt-in: it changes temp numbering (upstream renames those temps), so the output is equivalent but not
    byte-identical, which would break the differential tests. It is therefore gated by
    `pyqbe.util.options['ssa_input']`, which only paal's backend sets, and restores after each compile.

Together they cut the 4 s compile to 1.5 s.

### A latent miscompile, found by reading QBE's spec

QBE's `jnz` tests a *word*: given a long, it compares only the low 32 bits with 0 (doc/il.txt). Every NULL check the
lowering wrote as `jnz ptr` on a returned `PyObject*` would therefore take the error path for a valid object whose
address happened to be 4 GiB-aligned:

- the leaf-call error checks;
- the reboxes;
- the compares;
- the slot load;
- `FOR_ITER`'s `next`;
- `PyErr_Occurred`.

That's rare, but unbounded over a long run. `FunctionBuilder.jnz_nonnull` does a full 64-bit compare, and all eleven
pointer sites use it. Every remaining `jnz` branches on a compare result or a 0/1 flag.

### Tests

- `cpy/tests/test_cross_arch.py` pushes a corpus through lowering, passes, expansion (both refcount levels), pyqbe and
  pyasm for **arm64 and amd64**. Only amd64 runs here, but both must assemble.
- `cpy/tests/test_refcounts.py` tiers glue workloads up to the opto tier and runs them 2000 more times. Every touched
  object's refcount (receivers, non-immortal attribute values, containers, methods) must not drift, and allocated
  blocks must not grow. The test waits for the JIT thread to go quiet first, because its compiles allocate.
  - Negative controls run: dropping the decref store crashes in warm-up; skipping unknown-tag closes shows drift in the
    thousands.


## The eval-frame hook no longer takes a lock

The hook took a global mutex on every Python frame entry of every thread, compiled or not. With the hook installed
and nothing compiling, call-heavy code ran 3.2× slower, and 4 threads took 11× the single-thread wall time.

The common case, a known code object of the current session, is now lock-free:

- the installed state is published through one atomic pointer;
- the code state is read from `co_extra`, whose reads CPython makes lock-free;
- `status` and `entry` use acquire loads, and writers publish them with release stores;
- the `COUNTING → QUEUED` and tier-up transitions are claimed by compare-exchange, so exactly one caller takes the lock
  to enqueue;
- the per-thread "never JIT here" flag is a C++ `thread_local`, not a TSS lookup.

First sight of a code object, a stale install generation, and other interpreters keep the old locked path.

Two more serializers turned up once the lock was gone:

- **The `native_calls` stat** was stored on every call, which bounces the code state's cache line between threads. It
  is now counted only while a tier-up is armed (what it is for), or with `install(call_stats=True)`. The tests that
  assert on it pass that.
- **`paal_load_global`** converted CPython's stackref with `PyStackRef_AsPyObjectSteal`, which increfs a *deferred*
  reference. Module-level functions and classes have deferred refcounting precisely so that loading them touches no
  shared refcount, but paal made every global function load an atomic add on the function's refcount. It now returns
  the stackref bits (0 on error) and the recipe pushes them as-is.

Results:

- hook-only cost per frame entry: 111 → 61 ns;
- jitted code on 4 threads: 1.04× the single-thread wall time, against 4.14× before;
- ceval itself: 1.08×.


## What's next, in order of glue-suite payoff

- **Attribute reads on ordinary instances** still go through `PyObject_GetAttr`. They need CPython's
  `LOAD_ATTR_INSTANCE_VALUE` shape: a type-version guard, then the inline-values slot.
- **Method calls on ordinary classes** need the same: the method cache only takes `__slots__` types.
- **The in-place operators** (`t += x`) aren't specialized.
- **`FOR_ITER` over lists** is a shim call per iteration.
- **The periodic check on back-edges** is a call per iteration; it only needs to read the eval-breaker word.
- **Every Python call** still goes through vectorcall and the hook: direct jitted-to-jitted calls.
- **Refcount virtualization proper:** dup/close pair elimination across ops, once attribute loads produce values whose
  ownership the IR can see.

`make check` clean; the JIT suite (everything outside pyqbe/pyasm): 428 passed; pyqbe: 1352 passed.
