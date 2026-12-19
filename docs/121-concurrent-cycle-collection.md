# 121 - Concurrent Cycle Collection for Free-Threaded CPython 3.15t

> **Status:** **Stage 0** (reconnaissance probes & baseline measurements), **Layer 1** (2-level side-table
> mark bitmap & verified safe concurrent marker), and **Layer 2** (end-to-end concurrent cycle collector
> `paal.gc.collect()`) are implemented, benchmarked, and verified on `master`. **Layer 3** (background
> collector thread, allocation/rate triggering, pacing, and lifecycle) and **Layer 4** (parallel STW #2 mimalloc page
> sweep, O(1) inline-index verification, parallel work-stealing concurrent marking, and candidate-set extensions) are
> designed in detail below.
>
> **Architecture boundary:** Strictly C-extension only (zero CPython patches, zero hidden `libpython` symbols). All
> native code lives in a single self-contained C++20 translation unit (`paal/_rt/gc.cc`) with zero edits to any other
> `_rt/*.{cc,hh}` file and zero `RT_HELPER` additions (`11` helpers unchanged). Python access is walled off inside
> `paal/gc/` -- `paal` has no public GC API and never eagerly imports `paal.gc`. Verified across `g++`/`clang++`
> (`-U__linux__ -std=c++20 -Wall -Wextra -Werror`), full `make check` (`flake8`, `ruff`, `mypy` across 1,137 files),
> and 42/42 tests (`paal/gc/tests`, `test_independence.py`, `test_clean.py`).

---

## 1. Motivation, Constraints & Scope

Free-threaded CPython (`3.15.3t`, `Py_GIL_DISABLED`) replaces CPython's generational doubly-linked GC list with a
stop-the-world (STW) full-heap mimalloc scan in `gc_collect_main`:

1. `_PyEval_StopTheWorld(interp)` pauses every attached Python thread.
2. `_PyObject_MergePerThreadRefcounts`, BRC merge, and `_PyMem_ProcessDelayedNoDealloc` flush deferred refcount/free
   queues.
3. `gc_mark_alive_from_roots` traces the live object graph from interpreter globals and live thread stacks, setting
   `_PyGC_BITS_ALIVE` on every reachable tracked object (enabled with a 256-slot software prefetch ring buffer when
   `long_lived_total > 200,000`).
4. `gc_visit_heaps` walks every mimalloc `GC` and `GC_PRE` page across all active threads and abandoned segments,
   skipping and clearing `_PyGC_BITS_ALIVE`, and feeding only the unmarked residue into trial-deletion
   (`deduce_unreachable`).
5. Weakrefs are cleared, the world resumes (`_PyEval_StartTheWorld`), and `tp_finalize` / `tp_clear` / `Py_DECREF` run
   outside STW (with a brief second STW when un-invoked `tp_finalize` objects exist to check for PEP 442 resurrection).

For large live heaps, step 3 (`gc_mark_alive_from_roots`) dominates the STW pause. On our `paal_ast_corpus` workload
(3.92M tracked objects, 99.7% live), stock `gc.collect(2)` pauses all mutators for **381 ms**, of which **~355 ms
(>90%)** is live-graph marking and only **~21-23 ms** is scanning mimalloc pages.

Because stock CPython's `gc_collect_main` unconditionally runs `gc_mark_alive_from_roots` inside STW and cannot consume
an external mark set without patching CPython, a C-extension collector achieves real pause reduction by replacing
automatic stock collections (`gc.disable()`) with a **self-contained concurrent mark + short-STW verify + concurrent
reclaim** collector using only exported CPython 3.15t APIs and installed internal headers.

### Hard Constraints

- **Single-file C++ side:** All native GC machinery lives in `paal/_rt/gc.cc`, self-registering `gc_*` functions via
  `RT_METHOD` (`paal/_rt/registry.hh`). Zero global `PyObject*` state, zero `RT_HELPER` additions, and clean
  compilation under both Linux (`g++`) and Darwin (`clang++ -U__linux__`).
- **Strict wall-off:** `paal/gc/` depends only on `.. import _rt` and Python stdlib (with `paal/gc/bench.py` importing
  optional real workloads lazily via `importlib` inside isolated child processes only). Importing `paal` must never
  import `paal.gc`.
- **Zero hidden symbols:** Every CPython call must resolve via normal dynamic linking (`T` exports in
  `libpython3.15t.so`) or inline functions/structs in installed `include/python3.15t/internal/` headers.
- **Zero permanent mutator overhead:** Concurrent marking must not permanently degrade mutator-owned biased refcounts,
  thread ownership (`ob_tid`), `_PyObject_IsUniquelyReferenced`, or QSBR memory reclamation.

---

## 2. CPython 3.15.3t Internals & Audited Invariants

Every concurrency rule in `paal/_rt/gc.cc` was derived from direct inspection of CPython 3.15.3t internal headers and
disassembly of `libpython3.15t.so`. Nine findings shape the collector:

### 2.1 Dynamic Symbol Surface

Verified via `dlsym(RTLD_DEFAULT, ...)` on `libpython3.15t.so`:

- **Exported (`T`):** `_PyEval_StopTheWorld`, `_PyEval_StartTheWorld`, `PyUnstable_GC_VisitObjects`,
  `PyCriticalSection_Begin`/`End`, `_PyCriticalSection_BeginSlow`, `_PyWeakref_ClearRef`, `_PyGC_VisitFrameStack`,
  `_PyGC_VisitStackRef`, `PyRefTracer_SetTracer`, `_PyThreadState_New`.
- **Hidden (`t`, intentionally unused):** `_Py_RunGC`, `_Py_ScheduleGC`, `_PyGC_Collect`, `_Py_ExplicitMergeRefcount`,
  `_Py_brc_merge_refcounts`, `_PyObject_MergePerThreadRefcounts`, `mi_heap_visit_blocks`, `mi_abandoned_visit_blocks`.
- **Mimalloc inline accessibility:** In release builds (`MI_DEBUG == 0`, `MI_SECURE == 0`), `MI_ENCODE_FREELIST` is
  disabled. Active threads' `_Py_MIMALLOC_HEAP_GC` (heap index 2, `obj_offset = 0`) and `_Py_MIMALLOC_HEAP_GC_PRE`
  (heap index 3, `obj_offset = 2 * sizeof(PyObject*) = 16`) pages and free-lists (`page->free`, `page->local_free`,
  `mi_page_thread_free(page)`, and `heap->thread_delayed_free`) are directly readable in STW via `mi_block_nextx`.
  Note that `mi_heap_visit_blocks` normally drains `heap->thread_delayed_free` before iterating pages; a read-only
  walker must explicitly mark blocks from `heap->thread_delayed_free` into each page's free bitmap, or it will visit
  already-freed blocks. With that handled, our active-heap walker matches `PyUnstable_GC_VisitObjects` to the single
  object (`bitmap_mismatch_pages == 0`).

### 2.2 Finding 1: Lock-Free `_Py_TryIncrefCompare` Fails on Single-Thread-Owned Heaps

Disassembly of `_Py_MergeZeroLocalRefcount` shows that when `ob_ref_shared == 0`, the owning thread skips CAS and jumps
directly to `_Py_Dealloc`. Consequently, `_Py_TryIncRefShared` (`pycore_object.h`) unconditionally returns `0` whenever
`ob_ref_shared == 0 || ob_ref_shared == _Py_REF_MERGED`.

In real workloads, **49-99.4% of tracked objects sit at `ob_ref_shared == 0`**. Empirically, a lock-free
`try_incref_only` concurrent marker stops at **1 / 600,000 nodes** on a fresh 200k-node `doctree`.

**Solution (`lock_plain_incref`):** Hold a strong pin on `parent` and either:
- take **no lock** when `parent` is strictly immutable (`tuple`, `frozendict`, `frozenset`, `method`, `code`, `slice`,
  `CFunction`/`CMethod`, builtin descriptors, `mappingproxy`), or
- take `Py_BEGIN_CRITICAL_SECTION(parent)` (or `Py_BEGIN_CRITICAL_SECTION_MUTEX(&interp->types.mutex)` for heap types)
  on verified mutable objects.

While `parent` is locked (or immutable + pinned), `parent`'s reference guarantees `child` stays alive (`total_rc >= 1`)
for the entire duration of reading `child`, checking `_PyGC_BITS_TRACKED` and `MarkBitmap::test_and_set(child)`, and
executing `Py_INCREF(child)`. Non-GC leaves and already-marked back-edges are skipped with **zero atomics**.

### 2.3 Finding 2: Plain `Py_INCREF` Leaves Zero Residual State; `_Py_NewRefWithLock` Pollutes Permanently

Disassembly of `_Py_DecRefSharedDebug` proves why plain `Py_INCREF` + `Py_DECREF` under lock dominates
`_Py_NewRefWithLock`:

- **Plain `Py_INCREF` / `Py_DECREF`:** Non-owner `Py_INCREF` atomically transitions `ob_ref_shared: 0x0 -> 0x4`. On
  unpin, `_Py_DecRefSharedDebug` checks `shared <= 1` (false), CAS-subtracts `4` (`0x4 -> 0x0`), sees
  `0x0 != _Py_REF_MERGED (0x3)`, and returns immediately. Zero BRC queueing, `ob_tid` intact, `ob_ref_shared` restored
  to exact `0x0`, and `_PyObject_IsUniquelyReferenced` remains `True`.
- **`_Py_NewRefWithLock`:** Sets `_Py_REF_MAYBE_WEAKREF (0x1)` permanently (`0x0 -> 0x5`, unpin `-> 0x1`). This
  permanently falsifies `_PyObject_IsUniquelyReferenced` (`100,000 -> 0`) and forces every owner-thread deallocation
  through `_Py_MergeZeroLocalRefcount`'s atomic CAS, slowing bulk owner-thread deallocation of 200k `DocNode` objects by
  **+20.4%** (`60.8 ms -> 73.2 ms`) for only a ~14% speedup on a hypothetical second traversal.

### 2.4 Finding 3: Unlocked Private Writers on Both `list` and `set` (Heap-Edge Rule)

Bytecode and C disassembly audit of container writers in CPython 3.15.3t:

- **`list`:** `LIST_APPEND` (comprehensions) calls `_PyList_AppendTakeRef` **unlocked**, and `py_list_resize` frees the
  old item array via plain `PyMem_Free` (no QSBR) when `!_PyGC_BITS_SHARED`. Normal `list.append`, `list.__setitem__`,
  and `list.extend` lock `ob_mutex`.
- **`set`:** `SET_ADD` (set comprehensions) and `BUILD_SET` call `_PySet_AddTakeRef` -> `set_add_entry_takeref`
  **unlocked**, and `set_table_resize` frees `oldtable` via plain `PyMem_Free` (no QSBR) when `!_PyGC_BITS_SHARED`.
  Normal `set.add` and `set.update` lock `ob_mutex`.
- **Verified locked containers:** `dict` (`MAP_ADD`, `STORE_SUBSCR_DICT`, `DICT_MERGE`, `STORE_ATTR_WITH_HINT`),
  `cell`, `deque`, user instances (`STORE_ATTR_INSTANCE_VALUE`, `STORE_ATTR_SLOT`, `_PyObject_SetDict`,
  `PyObject_GenericGetDict`), `PyFunctionObject` (STW for `defaults`/`kwdefaults`/`code`; `ob_mutex` for
  `doc`/`module`/`dict`/`annotations`/`annotate`/`typeparams`), and heap `PyTypeObject` (`interp->types.mutex` + STW
  for `bases`/`mro`).
- **Audited unsafe-to-traverse C types (skipped concurrently, handled in STW #2):** `property` (`property_init`,
  `property_set__name__`), `classmethod` (`cm_init`), `staticmethod` (`sm_init`), and `functools.partial`
  (`partial_setstate`) mutate pointer fields without holding `ob_mutex`. Frames, generators, coroutines, and async
  generators are also skipped concurrently.

**Heap-edge rule:** A `list` or `set` (or subclass thereof) can only be mutated by an unlocked comprehension writer while
it exists solely on the constructing thread's evaluation stack. Once stored into any heap object or global, it is
reachable via a heap edge and safe to lock and traverse concurrently. Therefore STW #1 skips pinning direct stack-slot
`list`/`set` roots; if the container is also reachable from a heap edge, concurrent marking traverses it normally; if
strictly stack-only, STW #2 runs `finish_stack_priv_roots_stw` before sweeping.

### 2.5 Finding 4: `ob_gc_bits` Non-Atomic RMW and Bit-7 Reservation

In `pycore_gc.h`, mutators update `ob_gc_bits` via `_PyObject_SET_GC_BITS` (relaxed load + OR + relaxed store, not
atomic RMW). Therefore **no concurrent thread may ever write `ob_gc_bits`**: the concurrent mark set must live in an
out-of-line side table (`MarkBitmap`).

Bits `0..6` of `ob_gc_bits` are used by CPython (`TRACKED`, `FINALIZED`, `UNREACHABLE`, `FROZEN`, `SHARED`, `ALIVE`,
`DEFERRED`). Bit `7` (`0x80`) is unused by CPython 3.15.3t; Layer 2 uses it strictly inside STW (RAII-cleared before
leaving STW) as `kGcBitCandidate` for 1-load rejection of non-candidate edges during verification.

### 2.6 Finding 5: Non-Cyclic `_PyGC_BITS_DEFERRED` Objects

Functions, modules, code objects, and heap types with `_PyGC_BITS_DEFERRED` carry `+(_Py_REF_DEFERRED << 2)`
(`0x3ffffffffffffffc`) in `ob_ref_shared` so normal `Py_DECREF` never frees them directly (avoiding refcount traffic for
borrowed/deferred stack references). Consequently, a dead non-cyclic deferred object (such as a temporary class-body
function) sits in the heap with effective `raw_rc == 0` (after subtracting `_Py_REF_DEFERRED` and adding live deferred
stack refs). STW #2 must **include** `raw_rc == 0` deferred objects as reclaimable, strip `_PyGC_BITS_DEFERRED`, and
subtract `_Py_REF_DEFERRED` into merged `ob_ref_shared` before `tp_clear` + `Py_DECREF`.

### 2.7 Finding 6: Per-Thread Refcounting `unique_id` Disabling

In free-threaded CPython 3.15.3t, three object families use 1-based per-thread refcount IDs (`unique_id`, indexed at
`uid - 1` in `interp->unique_ids.table` and `tstate->refcounts.values`):
- Heap types: `PyHeapTypeObject::unique_id` (`Py_TPFLAGS_HEAPTYPE`)
- Code objects: `PyCodeObject::_co_unique_id`
- Dicts: `PyDictObject::_ma_watcher_tag >> DICT_UNIQUE_ID_SHIFT` (top 32 bits)

When reclaiming any such object in `delete_now`, folding `ts->refcounts.values[uid - 1]` is **not sufficient**: if
`unique_id` remains non-zero on the object, subsequent `Py_DECREF` calls during `tp_clear` / `subtype_dealloc` route
through `_Py_THREAD_DECREF_OBJECT` and write `-1` into `ts->refcounts.values[uid - 1]` instead of decrementing
`ob_ref_shared`, leaking the object until stock GC runs. Layer 2 mirrors `_PyObject_DisablePerThreadRefcounting` inside
STW: fold all threads' deltas into `ob_ref_shared`, clear the object's `unique_id` field to `0`, zero
`ts->refcounts.values[uid - 1]` on every thread, and return `interp->unique_ids.table[uid - 1]` to
`interp->unique_ids.freelist`.

### 2.8 Finding 7: BRC Queued Objects (`_Py_REF_QUEUED`) and QSBR Backlog Cliff

- **BRC (`_Py_REF_QUEUED`):** Non-owner `_Py_DecRefShared` already subtracts `1 << 2` from `ob_ref_shared` before
  pushing `op` onto the owner's `brc.objects_to_merge` stack; `brc.objects_to_merge` does **not** hold an extra `-1`.
  However, any object with `(ob_ref_shared & _Py_REF_SHARED_FLAG_MASK) == _Py_REF_QUEUED` still has a raw pointer inside
  an owner thread's BRC queue, so STW verification conservatively skips/defers it to the next cycle (never freeing an
  object still referenced by BRC).
- **QSBR backlog cliff:** Holding an attached `PyThreadState` without calling `_Py_qsbr_quiescent_state` blocks all
  mutators from reclaiming QSBR-delayed frees (`_PyMem_FreeDelayed`, dict/list table resizes, delayed mimalloc pages).
  Stage 0 measured **+231.6 MB RSS growth in 200 ms** under 4 churning threads, versus **+0.0 MB at 1 ms**. Hard design
  rule: collector thread(s) must call `_Py_qsbr_quiescent_state` every `<= 64` nodes (`< 0.1 ms`), yield promptly when
  `_PY_EVAL_PLEASE_STOP_BIT` is set, and detach (`Py_BEGIN_ALLOW_THREADS` -> `QSBR_OFFLINE`) whenever idle.

### 2.9 Finding 8: `paal/llpy` Interaction

`paal/llpy/lib/mappings.py` (`is_unique_unlocked`) checks `ob_mutex == 0`, `_st_fast_global()` (always `False` once
`>= 2` threads exist), and `ob_ref_local == 1 && ob_tid == tid && ob_ref_shared == 0`. Both taking
`Py_BEGIN_CRITICAL_SECTION` (`ob_mutex != 0`) and pinning (`ob_ref_shared != 0`) force compiled `paal` code onto its
locked path, preserving thread safety.

---

## 3. Soundness Proof (Why No Write Barrier Is Needed)

Our concurrent marker runs with **zero write barriers** in the interpreter. Without a write barrier, concurrent mutator
pointer swaps can cause both false negatives and false positives in `MarkBitmap`. Neither can ever cause memory
corruption or premature reclamation:

1. **False negative (a live object `X` is missed during concurrent mark):** `X` is absent from `MarkBitmap`, so STW #2
   places `X` in `residue`. Because `X` is live, it has at least one incoming reference from outside `residue` (a
   global, stack slot, C root, or marked object `B`). Because edges originating outside `residue` are **never**
   subtracted during trial deletion, `gc_refs(X) >= 1` after edge subtraction, rescuing `X` and its entire transitive
   closure in `residue`.
2. **False positive (an object `Y` was live when marked, then became unreachable before STW #2):** `MarkBitmap::test(Y)`
   returns true, so STW #2 skips `Y`. `Y` (and anything reachable from `Y`) simply survives as floating garbage for one
   cycle and is reclaimed on the next cycle.
3. **ABA address reuse (`X` marked, then freed by refcounting, then address reused for new object `X'` before STW #2):**
   STW #2 **never dereferences pointers stored in `MarkBitmap`**. It walks live mimalloc blocks and only queries
   `MarkBitmap::test(addr)`. Address reuse merely causes a harmless one-cycle false positive on `X'`.
4. **No dangling pointers during concurrent mark:** Every pointer on the concurrent worklist is strongly pinned with
   `Py_INCREF` before pushing and unpinned with `Py_DECREF` immediately after traversing (outside all locks).
5. **No resurrection races during concurrent reclaim:** Every `op` in `delete_now` is proven unreachable from all roots,
   stacks, C refs, and marked objects inside STW #2 (or STW #3 after `tp_finalize`), and every weakref pointing to `op`
   is cleared via `_PyWeakref_ClearRef` **before** `_PyEval_StartTheWorld`. After STW exits, no mutator can obtain a
   reference to `op`, so running `tp_clear` and `Py_DECREF` concurrently outside STW is race-free.

---

## 4. What Is Implemented Today (Stage 0, Layer 1, Layer 2)

### File Layout

| File | Role |
|---|---|
| `paal/_rt/gc.cc` | Single-file C++20 implementation: Stage 0 probes (`gc_measure_stw`, `gc_snapshot`, `gc_bench_pin`, `gc_inspect_refstate`, `gc_bench_mutator_refops`, `gc_qsbr_stats`, `gc_qsbr_hold`, `gc_symbol_recon`), Layer 1 (`MarkBitmap`, `ConcurrentMarker`, `gc_concurrent_mark`), Layer 2 (`PtrIndexTable`, `verify_candidates_stw`, `finish_stack_priv_roots_stw`, `gc_collect`). |
| `paal/_rt.pyi` | Typed stubs for the 10 `_rt.gc_*` functions. |
| `paal/gc/__init__.py` | Walled-off internal package exports. |
| `paal/gc/probe.py` | Frozen-dataclass wrappers (`StwResult`, `GcSnapshot`, `PinBenchResult`, `RefStateSummary`, `QsbrStats`, `ConcurrentMarkResult`, `CollectResult`) and `collect()`. |
| `paal/gc/bench.py` | Reproducible CLI benchmark runner (`./python -m paal.gc.bench --section all\|symbols\|stw\|workloads\|mark\|collect\|pin\|qsbr`). |
| `paal/gc/tests/test_probe.py` | Stage 0 probe & wall-off invariant tests. |
| `paal/gc/tests/test_layer1.py` | Layer 1 safe-type matrix (all 23 object shapes), stack-only heap-edge rule (Section 2.4), zero-residual-state proof, STW yielding, and 8-thread mutation stress test. |
| `paal/gc/tests/test_layer2.py` | Layer 2 parity, deferred refcounts & `unique_id`, live & dying weakref callbacks, PEP 442 single-shot/self-breaking/resurrecting `__del__`, generator `finally`, reentrancy, `gc.freeze()`, real abandoned segments from exited threads, and 8-thread concurrent collection stress test. |

### Key Data Structures & Mechanics

- **`MarkBitmap` (2-level chunked address bitmap):**
  - 32-byte address stride (`addr >> 5`), backed by `static_assert(sizeof(PyObject) >= 32)` (collision-free because no
    two live `PyObject`s can be closer than 32 bytes).
  - Lazy 16 KB chunks (`2,048` `uint64_t` words = `131,072` bits = **4 MB VA region per chunk**).
  - Open-addressed power-of-two directory (`chunk_key = addr >> 22`, Fibonacci mix) + 1-entry MRU cache (`test_cached`
    hits >99.9% on sequential mimalloc page scans).
  - Real footprint: **~0.67 bytes / marked object** (`2.65 MB` for 3.92M AST nodes; `132-564 KB` for typical heaps).
- **Safe concurrent traversal table (`ConcurrentMarker::traverse_concurrent`):**
  - *Lock-free immutable:* `tuple`, `NamedTuple`/tuple subclasses (`Py_TPFLAGS_TUPLE_SUBCLASS`), `frozendict`,
    `frozenset`, `method`, `code`, `slice`, `CFunction`/`CMethod`, builtin descriptors (`method_descriptor`,
    `member_descriptor`, `getset_descriptor`, `wrapper_descriptor`, `classmethod_descriptor`), `mappingproxy`.
  - *Critical-section locked:* `dict`, `list` (heap-edge only), `set` (heap-edge only), `cell`, `function`, `module`
    (`md_dict`), heap `type` (`interp->types.mutex` locked separately from any custom metaclass -- never nested),
    `subtype_traverse` user classes (exact `tp_base` slot walk including `_Py_AFTER_ITEMS`, managed dict / inline
    values, safe C bases), and C types with locked `tp_dictoffset != 0` or `Py_TPFLAGS_DICT_SUBCLASS` (`ast.AST`,
    `SimpleNamespace`, `BaseException`, `OrderedDict`, `defaultdict`).
  - *LIFO DFS worklist:* Switched from FIFO BFS to LIFO DFS, cutting `paal_ast_corpus` concurrent mark time **2.65x**
    (`754 ms -> 289 ms`, `74 ns/node`) and capping active pinned frontier at **1,525 / 3,924,489 objects** (`0.04%`).
- **Two-path STW #2 sweep:**
  - *Fast path (`abandoned_count == 0`):* Runs `finish_stack_priv_roots_stw` (only when `stack_priv_roots_skipped > 0`),
    sweeps active threads' `GC`/`GC_PRE` mimalloc pages, and runs `verify_candidates_stw(pin_offset=0)` in a single STW.
  - *Abandoned-segment path (`abandoned_count > 0`):* Calls exported `PyUnstable_GC_VisitObjects` (which stops the world
    and visits both active heaps and all OS-list + arena-backed abandoned segments) to pin unmarked residue objects
    (skipping frozen, immortal, `_Py_REF_QUEUED`, and `raw_rc <= 0`), then immediately verifies them in STW #2b with
    `pin_offset = 1`. Zero hidden symbols and zero dangling pointers.
- **PEP 442 finalizers & weakrefs (Option (a) single-shot parity):**
  - Weakrefs with callbacks on `unreach` are cleared via `_PyWeakref_ClearRef` inside STW #2 (live callbacks detached and
    invoked outside STW before `tp_finalize`; dying weakrefs dropped uncalled).
  - Weakrefs without callbacks are cleared inside STW #2 on `delete_now`, and left intact on `finalized_set` until STW
    #3 confirms non-resurrection (matching CPython 3.15.3t `wr_nocb` resurrection semantics bit-for-bit).
  - When `to_finalize` is non-empty, `_PyGC_BITS_FINALIZED` is set inside STW #2, `tp_finalize` runs outside STW, and a
    tiny STW #3 re-verifies **only `finalized_set`** (zero heap scan, `pin_offset = 1`, `from_finalized = true` so
    self-broken cycles with `rc == 0` subtract outgoing edges cleanly) to reclaim non-resurrected cycles in one call.
    When no finalizers are unreachable, STW #3 never runs (`0 us`).

---

## 5. Empirical Benchmarks (Stage 0, Layer 1, Layer 2)

All measurements taken on: **CPython `3.15.3` (`gil_enabled=False`, plain `-O3` build, no `--enable-optimizations` /
`--with-lto`), Linux x86_64, parallelism capped at `<= 8` threads.**

### 5.1 STW Entry/Exit Latency (`_PyEval_StopTheWorld` + `StartTheWorld`)

| Mode | Threads | `stop_p50` | `stop_p95` | `stop_max` | `tot_p50` | `tot_max` |
|---|---:|---:|---:|---:|---:|---:|
| `cpu_python` | 1 / 2 / 4 / 8 | 0.0 / 10.6 / 10.2 / 58.7 us | 0.1 / 11.5 / 13.4 / 64.3 us | 0.2 / 15.6 / 35.1 / 68.7 us | 0.1 / 12.8 / 15.8 / 71.8 us | 0.3 / 18.3 / 41.3 / 82.3 us |
| `alloc_churn` | 1 / 2 / 4 / 8 | 0.0 / 11.3 / 11.3 / 48.9 us | 0.1 / 13.2 / 14.3 / 59.5 us | 0.3 / 42.1 / 46.6 / 65.0 us | 0.1 / 13.8 / 17.9 / 65.1 us | 0.3 / 48.5 / 56.5 / 77.5 us |

### 5.2 Pin Protocol & Residual Refcount State (200k `doctree` + 100k Unique-Ref List)

| Mode | Visited | Locks | `failSh0` | Time | ns/node | Residual `sh0` | Residual `uniqRef` | Bulk Dealloc |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `doctree: try_incref (fresh)` | **1** | 0 | 2 | 0.00 ms | -- | -- | -- | -- |
| `doctree: lock_plain_incref` | **600,000** | 600,000 | 0 | 132.2 ms | 220.4 | **199,999 / 199,999** | **100,000 / 100,000** | **60.8 ms** |
| `doctree: lock_newref_w_lock` | 600,000 | 600,000 | 0 | 121.3 ms | 202.2 | 0 / 199,999 (`shMWR`) | **0 / 100,000** | **73.2 ms (+20.4%)** |
| `doctree: try_incref (after)` | 600,000 | 0 | 0 | 114.3 ms | 190.4 | -- | -- | -- |
| `tuple_tree: plain_incref` | 100,011 | **0** | 0 | 15.5 ms | 154.7 | -- | -- | -- |

### 5.3 QSBR Hold Backlog (4 Churning Mutator Threads + 1 Attached Hold Thread)

| Hold Duration | `wr_lag` | Delayed Free Chunks | Process RSS | RSS Delta |
|---:|---:|---:|---:|---:|
| 0 ms | 0 | 6 | 87.7 MB | baseline |
| 1 ms | 12 | 7 | 87.7 MB | **+0.0 MB** |
| 5 ms | 52 | 17 | 91.8 MB | +4.1 MB |
| 10 ms | 112 | 33 | 98.2 MB | +10.5 MB |
| 50 ms | 526 | 137 | 142.5 MB | +54.8 MB |
| 100 ms | 1084 | 278 | 202.7 MB | +115.0 MB |
| 200 ms | 2170 | 553 | 319.3 MB | **+231.6 MB** |

### 5.4 Layer 2 End-to-End `paal.gc.collect()` vs Stock `gc.collect(2)`

Each workload runs in an isolated fresh child process (`stock` = `gc.collect(2)`, `concurrent` = `paal.gc.collect()`,
`left` = leftover objects found by a follow-up `gc.collect(2)`):

| Workload | Tracked | **Stock GC** | **Total STW** | **STW Speedup** | STW #1 | STW #2 Sweep | STW #2 Verify | Conc. Mark | Conc. Reclaim | Collected (Ours / Stock) | `left` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `paal_ast_corpus` | 3,924,489 | **380.98 ms** | **24.63 ms** | **15.5x** | 80.7 us | 21.04 ms | 3.51 ms | 291.04 ms | 0.93 ms | 12,008 / 12,008 | **0** |
| `doctree_250k` | 822,648 | **49.24 ms** | **11.08 ms** | **4.4x** | 96.0 us | 6.10 ms | 4.88 ms | 76.87 ms | 1.93 ms | 30,000 / 30,000 | **0** |
| `doctree_slots_250k` | 572,648 | **34.11 ms** | **8.59 ms** | **4.0x** | 126.5 us | 3.64 ms | 4.82 ms | 41.92 ms | 1.92 ms | 30,000 / 30,000 | **0** |
| `json_records` | 257,648 | **21.72 ms** | **4.79 ms** | **4.5x** | 85.7 us | 1.89 ms | 2.82 ms | 23.62 ms | 1.12 ms | 15,000 / 15,000 | **0** |
| `mixed_cycles` | 412,648 | **34.35 ms** | **16.52 ms** | **2.1x** | 87.7 us | 3.80 ms | 12.62 ms | 33.70 ms | 3.66 ms | 70,000 / 70,000 | **0** |
| `foreign_heavy` | 192,650 | **14.21 ms** | **8.38 ms** | **1.7x** | 83.0 us | 1.99 ms | 6.30 ms | 10.37 ms | 0.00 ms | 0 / 0 | **0** |
| `stack_list_subgraph` | 342,649 | **21.71 ms** | **14.31 ms** | **1.5x** | 84.5 us | 13.07 ms | 1.16 ms | 5.42 ms | 0.00 ms | 0 / 0 | **0** |
| `stack_set_subgraph` | 92,648 | **7.42 ms** | **3.64 ms** | **2.0x** | 77.2 us | 2.74 ms | 0.82 ms | 4.50 ms | 0.00 ms | 0 / 0 | **0** |
| `bench_real:goyaml` | 54,882 | **6.66 ms** | **2.59 ms** | **2.6x** | 89.1 us | 0.65 ms | 1.85 ms | 6.86 ms | 0.25 ms | 2,321 / 2,296 | **0** |
| `bench_real:json_stream` | 70,419 | **9.47 ms** | **4.22 ms** | **2.2x** | 78.7 us | 0.91 ms | 3.24 ms | 6.40 ms | 0.73 ms | 8,058 / 7,976 | **0** |
| `bench_real:reflect` | 64,909 | **8.10 ms** | **3.62 ms** | **2.2x** | 78.6 us | 0.74 ms | 2.80 ms | 5.91 ms | 0.60 ms | 7,754 / 7,720 | **0** |
| `bench_real:jq` | 95,298 | **13.82 ms** | **6.50 ms** | **2.1x** | 87.1 us | 1.13 ms | 5.27 ms | 8.03 ms | 1.41 ms | 20,351 / 20,241 | **0** |
| `bench_real:btreemap` | 71,928 | **9.57 ms** | **4.56 ms** | **2.1x** | 70.5 us | 0.90 ms | 3.60 ms | 6.39 ms | 0.85 ms | 9,747 / 9,678 | **0** |
| `bench_real:marshal` | 112,440 | **16.75 ms** | **8.97 ms** | **1.9x** | 94.7 us | 1.64 ms | 7.24 ms | 9.41 ms | 1.90 ms | 17,331 / 17,176 | **0** |
| `bench_real:sql_render` | 107,205 | **15.87 ms** | **8.68 ms** | **1.8x** | 154.8 us | 1.42 ms | 7.02 ms | 8.61 ms | 1.89 ms | 19,088 / 18,942 | **0** |
| `baseline_empty` | 42,647 | **3.02 ms** | **1.06 ms** | **2.9x** | 71.9 us | 0.31 ms | 0.67 ms | 2.24 ms | 0.00 ms | 0 / 0 | **0** |

---

## 6. Layer 3 Design: Background Collector Thread, Triggering, Pacing & Lifecycle

Layer 2 delivers a complete synchronous `paal.gc.collect()`. Layer 3 turns it into an autonomous background service that
replaces stock automatic GC while keeping tail latency low, RSS bounded, and CPU overhead controlled.

### 6.1 Python & Native Surface

All Layer 3 functions stay internal to `paal.gc` (backed by `_rt.gc_daemon_*` or a small state controller inside
`paal/_rt/gc.cc`):

- `paal.gc.start(*, disable_stock_gc=True, poll_interval_ms=25.0, min_alloc_delta=20_000, growth_ratio=0.10,
  min_interval_ms=50.0, max_interval_ms=30_000.0, cpu_duty_limit=0.25, batch_qsbr=64, max_workers=1) -> None`
- `paal.gc.stop(*, restore_stock_gc=True, timeout_s=5.0) -> None`
- `paal.gc.is_running() -> bool`
- `paal.gc.trigger(*, wait=False) -> CollectResult | None` (wakes the daemon immediately; optionally waits for the cycle
  to finish and returns its `CollectResult`)
- `paal.gc.stats() -> DaemonStats` (cumulative cycles, collected, finalizers, resurrected, trigger reasons, p50/p95/max
  STW pause histograms, mark CPU time, idle backoff state, and last-cycle telemetry)

### 6.2 Collector Thread Architecture & QSBR/Shutdown Safety

**Why a Python `threading.Thread` (or `PyThreadState`-attached C++ thread) instead of an unattached OS thread:**
Phase 3/4 runs arbitrary Python `tp_clear`, `tp_dealloc`, weakref callbacks, and `tp_finalize` (`__del__`), and Phase 1
calls `Py_BEGIN_CRITICAL_SECTION`, which requires a valid attached `PyThreadState`. Using a dedicated daemon
`threading.Thread(name='paal-gc')` calling into a single C++ blocking loop `_rt.gc_daemon_loop(...)` (or sleeping in
C++ inside `Py_BEGIN_ALLOW_THREADS`) gives us clean CPython thread registration, proper exception/traceback frames if a
`__del__` logs an unraisable error, and zero custom `PyThreadState_New` teardown edge cases.

**Idle state = `QSBR_OFFLINE`:**
While sleeping between polls or pacing slices, the collector thread **must** stay inside `Py_BEGIN_ALLOW_THREADS`
(waiting on a `std::mutex` + `std::condition_variable` with `wait_for(poll_interval)`). Being detached guarantees:
1. `ts->qsbr->seq == QSBR_OFFLINE (0)` -- zero interference with QSBR grace periods and **0 MB RSS drag** while idle.
2. Any `_PyEval_StopTheWorld` triggered by a mutator (e.g. `func.__defaults__ = ...` or manual `gc.collect()`) never
   waits on the sleeping collector thread.
3. `stop()` wakes the `std::condition_variable` immediately (`< 50 us` shutdown latency) instead of waiting out a sleep
   interval.

**Shutdown, `atexit`, `fork`, and interpreter finalization safety:**
- Register an `atexit` hook on `start()` that calls `stop(restore_stock_gc=True)` BEFORE interpreter finalization begins
  (`interp->finalizing != 0`).
- Inside the C++ daemon loop, check `_Py_atomic_load_int_relaxed(&interp->finalizing) != 0` at every wakeup and before
  entering STW #1 / STW #2 / STW #3; if finalizing, exit the loop immediately without touching the heap.
- Register `os.register_at_fork(before=..., after_in_parent=..., after_in_child=...)` on POSIX:
  - `before`: pause/drain any in-flight collection or stop the daemon thread so the child never inherits a locked mutex
    or `g_collect_in_progress == true`.
  - `after_in_child`: reset daemon state (`g_collect_in_progress = false`, `running = false`), optionally re-enable
    stock GC unless configured to auto-restart.
- **No `paal` scratch/clean heap contamination:** The `paal-gc` thread allocates zero long-lived Python objects (its
  `MarkBitmap`, `worklist`, `residue`, and `PtrIndexTable` are pure C++ allocations via `std::malloc`/`std::vector`,
  reused across cycles on the daemon's C++ `CollectorContext` so steady-state cycles do zero heap churn!). When
  `paal.gc.stats()` is called, Python dicts are constructed on the caller's thread from plain C++ integer structs.
  Therefore `paal-gc` remains 100% invisible to `paal`'s `CleanRunner`/`ScratchRunner` segment-isolation invariants.

### 6.3 Triggering Policy Without CPython Allocation Hooks

Stock CPython triggers GC inside `gc_alloc` when `interp->gc.young.count > threshold0` and
`young.count > long_lived_total / threshold1`. Because we do not patch `gc_alloc` (and want zero per-allocation hook
overhead on mutators), Layer 3 polls existing CPython counters directly from C++ while detached (`Py_BEGIN_ALLOW_THREADS`
can read atomic/relaxed scalar counters on `interp->gc` safely without acquiring any Python lock!):

#### Observable Signals (Zero Mutator Cost)

1. **`interp->gc.young.count`** (`Py_ssize_t`): CPython's allocator (`_PyObject_GC_New` / `_PyObject_GC_Track`)
   **continues incrementing `interp->gc.young.count` even while `gc.disable()` is active!** (Verify at Layer 3 start:
   `gc_alloc` increments `young.count` unconditionally and only gates `_Py_ScheduleGC` on `gc->enabled`.)
2. **Resetting `interp->gc.young.count` & updating `interp->gc.long_lived_total` inside STW #2:**
   After STW #2 computes `live_after = sweep_tracked - collected`:
   - Set `interp->gc.long_lived_total = live_after` (exact live tracked count!).
   - Reset `interp->gc.young.count = 0` inside STW #2!
   - Now `interp->gc.young.count` directly measures **exact net tracked allocations since the last concurrent
     collection**, with **zero extra instructions on the mutator allocation path**!
3. **Fallback / corroborating signal (if `young.count` ever lags or wraps):** Process RSS (`/proc/self/statm` on Linux,
   `mach_task_basic_info` on macOS) and mimalloc `GC`/`GC_PRE` page count sampled at STW #2.

#### Adaptive Trigger & Hysteresis Formula

A naive fixed-allocation trigger thrashes on workloads with a huge stable live heap (`paal_ast_corpus`: 3.92M live
objects, ~290 ms concurrent mark) that allocate small temporary non-cyclic objects. Conversely, a purely ratio-based
trigger delays collection too long on small heaps with rapid cyclic garbage.

Layer 3 combines a **hybrid growth threshold** with **yield-based backoff**:

```text
effective_threshold = max(
    min_alloc_delta,                                   // default: 20,000 tracked allocs
    int(long_lived_total * growth_ratio * backoff)     // default: growth_ratio = 0.10 (10% of live heap)
)
```

Trigger fires on poll tick when:
- `elapsed_since_last_cycle >= min_interval_ms` (default 50 ms) **AND**
  - `young_count >= effective_threshold`, **OR**
  - `rss_bytes >= last_post_gc_rss * rss_growth_trigger` (e.g. `1.5x` AND `rss_delta >= 64 MB`, catching C-backed
    objects whose Python header count is small but native payload is large), **OR**
  - `elapsed_since_last_cycle >= max_interval_ms` AND `young_count > 0` (safety net so long-idle cyclic garbage
    eventually reclaims).

**Backoff / hysteresis (anti-thrash on stable live heaps):**
Define cycle yield `y = collected / max(1, young_count_at_trigger)` and `mark_ratio = collected / max(1, sweep_tracked)`:
- If `y < 0.02` and `collected < 1_000` (almost all allocations were non-cyclic and already freed by refcounting):
  multiply `backoff = min(8.0, backoff * 2.0)`. This prevents re-scanning a 4M-object live heap every 2 seconds when
  there are no cycles!
- If `y >= 0.10` or `collected >= 10_000` (real cyclic garbage is accumulating): reset `backoff = 1.0`.
- Also track **allocation velocity** `v_alloc = delta(young_count) / dt` and last mark duration `T_mark`:
  - **Proactive lead time:** If `young_count + v_alloc * T_mark >= effective_threshold`, start the concurrent mark early
    so collection finishes *before* memory spikes above the target watermark!

### 6.4 Cooperative Pacing & CPU Budget

On CPU-saturated systems (e.g., all 8 vcores busy running Python workers), an unthrottled concurrent mark thread
competes 1:1 with a mutator core for CPU and L3 cache bandwidth.

Layer 3 adds an optional **duty-cycle pacer** inside `ConcurrentMarker::drain_concurrent`:
- Every `pace_chunk` nodes (e.g. `2,048` nodes ~= `150-200 us` of mark work, already aligned with `batch_qsbr = 64`):
  1. Check elapsed mark time `work_ns` in the current slice.
  2. Compute target sleep `sleep_ns = work_ns * (1.0 / cpu_duty_limit - 1.0)` (capped at e.g. `2 ms` per slice; `0` when
     `cpu_duty_limit >= 1.0` or when `young_count >= 2 * effective_threshold` emergency catch-up mode).
  3. If `sleep_ns >= 50_000` (50 us): report `_Py_qsbr_quiescent_state`, release thread via `Py_BEGIN_ALLOW_THREADS`,
     sleep on the daemon's stop condition variable for `sleep_ns` (so `stop()` or `trigger(wait=True)` cancels pacing
     immediately!), and reattach via `Py_END_ALLOW_THREADS`.
- Notice the dual benefit: pacing **simultaneously** caps collector CPU share (e.g. 25% of 1 core), keeps QSBR lag at
  0 during every sleep slice, and yields cleanly to any mutator STW!
- **Urgency escalation:** If mutators allocate faster than the paced collector can keep up (`young_count` crosses
  `2x effective_threshold` mid-mark), automatically drop pacing (`sleep_ns = 0`) until the cycle finishes.

### 6.5 Persistent Buffer Reuse on `CollectorContext`

In Layer 2, `gc_collect` constructs and frees `MarkBitmap`, `worklist`, and `residue` on every call. In Layer 3,
`CollectorContext` keeps reusable C++ buffers across cycles:
- `MarkBitmap::clear()` zeroes existing 16 KB chunks via `memset` (zero `malloc`/`free` in steady state; shrink/free
  excess chunks if `chunks > 2 * active_chunks_highwater` over 4 consecutive cycles).
- `worklist` and `residue` vectors retain capacity (trimmed if capacity > 4x last peak).
- Eliminates allocator churn on the collector thread and shaves ~0.2-0.5 ms off STW #2 `residue` vector growth.

### 6.6 Layer 3 Verification Plan

1. **Lifecycle & safety tests:** `start()`/`stop()` idempotency, rapid start/stop cycling, `atexit` clean shutdown in a
   subprocess with active mutators, `trigger(wait=True)` vs `trigger(wait=False)`, stock `gc.isenabled()` save/restore,
   and `fork()` safety (Linux).
2. **Triggering & backoff tests:** verify `young.count` resets after collection, verify backoff doubles on cycle-free
   churn and resets on cyclic garbage, verify RSS growth stays flat over a 30-second continuous cyclic-allocation soak
   across 4 mutator threads with stock GC disabled.
3. **Mutator tail-latency benchmark (`./python -m paal.gc.bench --section daemon`):**
   - Run 4-7 mutator threads performing timed request units (each unit allocates cyclic + non-cyclic objects against a
     250k-node or 1M-node live heap) for 10 seconds under:
     1. Stock CPython GC (`gc.enable()`)
     2. `paal.gc.start()` background concurrent GC (`gc.disable()`)
   - Measure **mutator request p50 / p95 / p99 / p99.9 / max latency**, **aggregate throughput (req/s)**, **peak RSS**,
     and **GC STW pause distribution**!

---

## 7. Layer 4 Design: Parallelism & Sub-5 ms STW Pauses

Looking at Layer 2's measured STW #2 breakdown across all 16 workloads reveals the **exact two bottlenecks** remaining
inside STW #2:

1. **STW #2 mimalloc page sweep (`stw2Swp`):** `21.04 ms` on `paal_ast_corpus` (3.92M tracked objects), `6.10 ms` on
   `doctree_250k` (823k objects). Scales linearly with total heap size (`~5.3 ns / tracked object`).
2. **STW #2 residue verification (`stw2Ver`):** `12.62 ms` on `mixed_cycles` (70k residue), `7.24 ms` on
   `bench_real:marshal` (37k residue), `4.88 ms` on `doctree_250k` (33k residue). Dominated by `PtrIndexTable::find`
   random hash lookups on internal cycle edges (`~150-180 ns / residue object`).
3. **Concurrent mark wall time (`mark_ms`):** `291 ms` on `paal_ast_corpus` (3.92M objects), `77 ms` on `doctree_250k`.
   Single-threaded concurrent mark is fine when allocation rate is moderate, but on 8-core high-allocation-rate services
   parallelizing concurrent mark keeps cycle latency low so floating garbage stays small.

Layer 4 attacks each bottleneck incrementally in four sub-layers (all strictly capped at `<= 8` worker threads):

---

### 7.1 Layer 4a: Parallel STW #2 Mimalloc Page Sweep (Highest ROI, Lowest Risk)

**Core insight:** Inside STW #2, **all Python threads are stopped**, so every mimalloc page, free-list, `ob_gc_bits`,
and `MarkBitmap` is **100% read-only**. Parallelizing the page sweep requires **zero Python locks, zero refcount ops,
zero `PyThreadState`s on the sweep workers, and zero atomics on `MarkBitmap`**.

#### Persistent Non-Python Helper Pool (`SweepPool`)

Spawn `W = min(max_workers - 1, 7)` (so coordinator + `W <= 8` cores total) plain C++ `std::thread`s **without**
creating `PyThreadState`s:
- Because they are **not** Python threads:
  - `_PyEval_StopTheWorld` never stops them (they do not exist in `interp->threads.head`).
  - They have no `qsbr` slot (`0` QSBR interaction).
  - They allocate zero Python objects and zero mimalloc GC pages.
  - Between STW #2 sweeps, they sleep on a lightweight generation barrier (`std::mutex` + `std::condition_variable`,
    plus optional short spin on wakeup), consuming **0% CPU** when idle.

#### Two-Phase Parallel Sweep Protocol Inside STW #2

1. **Sequential page inventory (`< 0.1 ms`):**
   While world is stopped, coordinator walks `interp->threads.head` -> `heaps[GC, GC_PRE]`:
   - For each heap, collect `thread_delayed_free` blocks into a flat array of `(const mi_page_t *page, mi_block_t *blk)`
     sorted by `page` pointer (usually 0-50 blocks, `< 5 us`), replacing the `std::unordered_map` per heap.
   - Emit a flat `std::vector<SweepPageTask>` where each `SweepPageTask` holds:
     ```cpp
     struct SweepPageTask {
         const mi_page_t *page;
         size_t obj_offset;        // 0 (GC) or 16 (GC_PRE)
         uint32_t delayed_begin;   // slice into sorted delayed-free array
         uint32_t delayed_end;
     };
     ```
   - Skip empty pages (`page->used == 0 && tf == nullptr && delayed_begin == delayed_end`) immediately.
   - Only wake `SweepPool` when `tasks.size() >= 64` (small heaps like `baseline_empty` run inline on the coordinator
     with zero wakeup latency!).
2. **Dynamic parallel sweep (zero contention):**
   - Shared `std::atomic<size_t> next_task{0}`.
   - Coordinator + `W` helpers each loop claiming chunks of `kPageChunk = 8` tasks via
     `next_task.fetch_add(8, std::memory_order_relaxed)`.
   - Each worker holds its **own stack-local**:
     - `uint64_t cache_key = MarkBitmap::kEmptyKey; const uint64_t *cache_words = nullptr;` (1-entry MRU bitmap cache --
       **zero shared writes on `MarkBitmap`!**)
     - `std::vector<uint64_t> free_bits;`
     - `std::vector<PyObject *> local_residue;`
     - `int64_t local_tracked = 0, local_marked = 0, local_frozen = 0;`
   - On each `SweepPageTask`:
     - Fast all-live page check (`used == cap && free == nullptr && local_free == nullptr && tf == nullptr && no_delayed`)
       scans blocks linearly with software prefetching (`__builtin_prefetch(blk + 4 * bsize, 0, 1)`).
     - Mixed page builds `free_bits` locally and iterates `~free_bits[w]` with `__builtin_ctzll`.
     - For each live tracked `op`: if `bitmap.test_cached(op, cache_key, cache_words)` -> `local_marked++`, continue!
       Else if frozen -> `local_frozen++`, continue! Else -> `local_residue.push_back(op)`.
3. **Barrier join & merge (`< 0.05 ms`):**
   - Once all workers finish, coordinator concatenates `local_residue` vectors (typically 10k-30k pointers total ->
     `< 30 us` memcpy!) and sums `tracked`/`marked`/`frozen`.

#### Handling Abandoned Segments Under Layer 4a

- Check `interp->mimalloc.subproc->abandoned_count` inside STW #2.
- Check `interp->mimalloc.subproc->abandoned_os_list_count`:
  - If `abandoned_count == 0`: pure parallel `SweepPool` fast path (single STW #2).
  - If `abandoned_count > 0 && abandoned_count == abandoned_os_list_count` (all abandoned segments are on the OS segment
    list `interp->mimalloc.subproc->abandoned_os_list`, directly visible in `mimalloc/types.h`!): walk
    `abandoned_os_list` -> segment slices -> pages matching `GC`/`GC_PRE` heap tags and add them directly to
    `SweepPageTask`! Still **single STW #2** and **fully parallel**!
  - Otherwise (arena-backed abandoned segments exist): fall back cleanly to Layer 2's `PyUnstable_GC_VisitObjects` +
    STW #2b path (100% sound, zero hidden symbols).

#### Projected Impact of Layer 4a

- `paal_ast_corpus` (3.92M objects): `stw2Swp` drops from **`21.04 ms` -> `~3.5-5.0 ms`** at 8 threads (**total STW
  pause `~7-9 ms` vs stock `381 ms` = ~45-50x reduction!**).
- `doctree_250k` (823k objects): `stw2Swp` drops from **`6.10 ms` -> `~1.0-1.5 ms`**.

---

### 7.2 Layer 4b: O(1) Inline-Index STW #2 Verification (Eliminating `PtrIndexTable`)

**Root cause of `stw2Ver` latency (`12.6 ms` on `mixed_cycles`, `7.2 ms` on `bench_real:marshal`):**
During `flat_subtract_cb` and `flat_propagate_cb`, every internal edge between two candidates hashes the target pointer
and probes `PtrIndexTable` (a multi-megabyte open-addressed hash table). Even with `kGcBitCandidate` rejecting
non-candidates, 70k unreachable cyclic objects have ~200k internal candidate-to-candidate edges, causing ~200k L2/L3
hash-table probes.

#### Design: Temporarily Stash Dense `cand_idx` in `op->ob_tid` Inside STW (With Exact RAII Restoration)

Remember that stock CPython overwrites `op->ob_tid` with `gc_refs` inside STW and reconstructs `ob_tid` afterward from
`_mi_ptr_segment(op)->thread_id` (which is fragile if an object was already unowned `ob_tid == 0` or migrated).

We can do something **cleaner, 100% exact, and independent of mimalloc segment internals**:

1. Inside `verify_candidates_stw` (world is stopped!), allocate `std::vector<uintptr_t> saved_tid(n)` (`8 bytes` per
   candidate -- half the size of `PtrIndexTable`!).
2. For each included candidate `i` (`op = candidates[i]`):
   - Save exact original `saved_tid[i] = op->ob_tid;` (preserves `0` / `_Py_UNOWNED_TID` and real thread IDs with 100%
     fidelity!).
   - Store `op->ob_tid = static_cast<uintptr_t>(i);`
   - Set `op->ob_gc_bits |= kGcBitCandidate;`
3. An RAII guard `RestoreTidAndBitGuard` restores `op->ob_tid = saved_tid[i]` (except for objects in `delete_now` whose
   `ob_tid` was intentionally zeroed during deferred/per-thread merge!) and clears `kGcBitCandidate` on every included
   candidate before `verify_candidates_stw` returns.
4. **Now look at `flat_subtract_cb` and `flat_propagate_cb`:**
   ```cpp
   static int
   inline_subtract_cb(PyObject *op, void *arg) noexcept
   {
       if (op == nullptr) {
           return 0;
       }
       if ((_Py_atomic_load_uint8_relaxed(&op->ob_gc_bits) & kGcBitCandidate) == 0) {
           return 0;
       }
       // O(1) direct index right from the object header (already in L1 cache with ob_gc_bits!)
       uint32_t idx = static_cast<uint32_t>(op->ob_tid);
       (*static_cast<std::vector<Py_ssize_t> *>(arg))[idx] -= 1;
       return 0;
   }
   ```
   - **Zero `PtrIndexTable` allocation!**
   - **Zero hashing, zero linear probing, zero 2-8 MB L3 cache thrashing!**
   - `op->ob_tid` sits in the **exact same 64-byte cache line** (offset `0x00`) as `op->ob_gc_bits` (offset `0x0b`)!
   - The **only** remaining lookup by pointer is during `unique_ids` folding (`~2,000` entries) and `deferred_stack`
     scanning (`~50` stack refs) and `clear_weakrefs_for_object_stw` (`wr` membership): ALL THREE can ALSO check
     `if (op->ob_gc_bits & kGcBitCandidate) idx = (uint32_t)op->ob_tid;` directly in **O(1)**!!
   - **Wait -- check safety invariant for `unique_ids` & `deferred_stack`:**
     To use `kGcBitCandidate` + `ob_tid` for `unique_ids` and `deferred_stack` too, simply tag **all** `candidates[0..n)`
     with `saved_tid[i] = op->ob_tid; op->ob_tid = i; op->ob_gc_bits |= kGcBitCandidate;` first, fold `unique_ids` and
     `deferred_stack` in O(1), and then clear `kGcBitCandidate` on any excluded object (immortal / `_Py_REF_QUEUED` /
     `raw_rc <= 0`) before running `inline_subtract_cb`!
     - Double-check: can `candidates` contain duplicate pointers? Never on active-heap / `PyUnstable_GC_VisitObjects`
       sweeps (every mimalloc block is visited at most once) and never on `finalized_set` (each `idx` added once). Even
       so, checking `(op->ob_gc_bits & kGcBitCandidate) == 0` when tagging naturally guards against accidental duplicates!
     - Double-check: does any CPython `tp_traverse` inspect `op->ob_tid`? No -- stock CPython itself overwrites
       `op->ob_tid` with `gc_refs` before calling `tp_traverse` on every single object during `gc_collect_main`!
     - Double-check: what about `Py_INCREF(op)` in Step 5 (`pin_offset == 0`)? **Restore `op->ob_tid = saved_tid[i]`
       BEFORE calling `Py_INCREF(op)` in Step 5!** Because `Py_INCREF` compares `op->ob_tid == current_tid` to decide
       local vs shared increment! Restoring `saved_tid[i]` right after reachability/partitioning (before Step 5's
       `Py_INCREF` and `_PyWeakref_ClearRef`) keeps `Py_INCREF` 100% exact!

#### Optional Parallel Edge Subtraction (When `residue.size() >= 16,384`)

With `PtrIndexTable` gone and `inline_subtract_cb` doing a direct array access, edge subtraction can also be dispatched
across `SweepPool` when `residue.size() >= 16,384`:
- Replace `gc_refs[idx] -= 1` with `std::atomic_ref<Py_ssize_t>(gc_refs[idx]).fetch_sub(1, std::memory_order_relaxed)`
  (C++20!).
- Note: `tp_traverse` callbacks are pure read-only traversals (verify no `tp_traverse` mutates object state; CPython's
  `tp_traverse` contract forbids mutation during GC, and `SweepPool` workers never call Python code or allocate).
- Projected impact of Layer 4b (inline index alone, even single-threaded): cuts `stw2Ver` **3-5x** (`mixed_cycles`:
  `12.6 ms -> ~2.5-3.5 ms`; `bench_real:marshal`: `7.2 ms -> ~1.5-2.0 ms`; `doctree_250k`: `4.9 ms -> ~1.2-1.5 ms`),
  pushing `bench_real:*` total STW speedups from `2x` to **`4-6x`** and `doctree_250k` from `4.4x` to **`~15-20x`**
  when combined with Layer 4a!

---

### 7.3 Layer 4c: Parallel Concurrent Marking (`<= 8` Attached Python Workers)

Once Layer 4a + 4b reduce STW #2 to `~2-8 ms` even on 4M-object heaps, the remaining wall-clock cost (non-STW,
affecting floating garbage duration and memory headroom on high-allocation-rate workloads) is concurrent marking
(`291 ms` on `paal_ast_corpus`, `77 ms` on `doctree_250k`).

#### Lock-Free / Concurrent `MarkBitmap`

Upgrade `MarkBitmap` for multi-threaded concurrent marking without slowing single-threaded sweeps:

1. **Atomic bit word updates:**
   - Replace `uint64_t` chunk words with `std::atomic<uint64_t>` (same 16 KB size, lock-free on x86_64/arm64).
   - `atomic_test_and_set(p)`:
     - Fast pre-check: `if ((w.load(relaxed) & mask) != 0) return false;` (avoids dirtying shared cache lines on
       already-marked hot nodes like `sys.modules`, `builtins`, common classes, and functions!).
     - Only when the bit is 0: `uint64_t prev = w.fetch_or(mask, std::memory_order_relaxed); return (prev & mask) == 0;`
   - STW #2 read-only `test_cached`: uses plain `w.load(std::memory_order_relaxed)` -- identical codegen to non-atomic
     load!
2. **Thread-safe chunk directory without lock contention on the hot path:**
   - **Option 1 (Simplest, zero-overhead read path):** Keep a 2-level fixed-root / RCU-style directory:
     - On 48-bit user VA spaces (Linux x86_64 / arm64, macOS arm64), `chunk_key = addr >> 22` is a 26-bit integer
       (`0 .. 64M`).
     - Split `chunk_key` into `L1 = chunk_key >> 13` (13 bits = `8,192` root slots = **64 KB static/heap root array** of
       `std::atomic<L2Table *>`) and `L2 = chunk_key & 8191` (`8,192` pointers = **64 KB per touched 32 GB VA region**
       of `std::atomic<std::atomic<uint64_t> *>`!).
     - **WAIT -- LOOK HOW CLEAN THAT 3-LEVEL FIXED RADIX TREE IS:**
       - `L1` (root): 8,192 atomic pointers = **64 KB**, allocated once, NEVER resized!
       - `L2` (mid): 8,192 atomic pointers = **64 KB** per 32 GB VA region (a typical process touches 1-3 regions =
         64-192 KB total!), allocated lazily with `compare_exchange_strong` (no mutex, no resize, wait-free reads!).
       - `L3` (leaf chunk): 16 KB bitmap covering 4 MB VA region, allocated lazily with `compare_exchange_strong`!
       - **Zero locks, zero directory resizing, 100% wait-free concurrent reads AND writes, AND handles full 48-bit VA
         (up to 256 TB) with O(1) worst-case lookup (and 1-entry thread-local MRU cache hits >95%!)**!
       - On 57-bit VA Linux (5-level paging), guard `L1 >= 8192` with a fallback mutex-protected overflow map (never hit
         on standard 48-bit addresses).

#### Chunked Work-Stealing Worklists (Preserving LIFO Cache Locality)

- Each of the `M` attached Python mark worker threads (`M <= 8`, e.g. `M = 2..4` default for concurrent mark to leave
  cores for mutators) owns:
  - A local LIFO stack of `WorkChunk *` blocks (each `WorkChunk` holds `256` pinned `PyObject *` pointers = 2 KB).
  - Normal push/pop touches **only** the worker's active `WorkChunk` (zero atomics, 100% LIFO L1 locality!).
  - When a worker has `>= 2` full `WorkChunk`s and a shared atomic flag `stealers_waiting > 0` is set, it publishes one
    full `WorkChunk` (256 pointers in a single atomic push!) onto a small global `std::mutex`-protected shared chunk
    stack and wakes one waiting worker.
  - When a worker's local stack empties, it pops a full `WorkChunk` from the global stack; if empty, it decrements
    `active_workers` (detaching via `Py_BEGIN_ALLOW_THREADS` while waiting on the termination condition variable so idle
    mark workers are `QSBR_OFFLINE`!). When `active_workers == 0` and global stack is empty, all mark workers finish!
- **Root distribution from STW #1:** STW #1 splits the initial pinned roots across `WorkChunk`s on the global stack so
  all `M` workers immediately start with parallel subtrees (e.g. different modules in `sys.modules` and different thread
  stacks).
- **Contention mitigation on hot containers:**
  - `MarkBitmap`'s pre-check `if ((w.load(relaxed) & mask) != 0) return;` ensures each shared container (`sys.modules`,
    `builtins`, module dicts, common heap types) is claimed and locked by **exactly ONE worker** (winner of
    `fetch_or`). No two workers ever traverse or lock the same object!
  - Every worker independently calls `_Py_qsbr_quiescent_state` every 64 nodes and yields on `_PY_EVAL_PLEASE_STOP_BIT`.

#### Projected Impact of Layer 4c

- `paal_ast_corpus` concurrent mark (`291 ms` on 1 thread): expected **`~90-110 ms` on 4 workers** (near-linear scaling
  across independent module ASTs in `trees` dict, keeping floating garbage window short under heavy allocation rates).

---

### 7.4 Layer 4d: Beyond Full-Heap Sweep -- Candidate-Set / Generational Tradeoffs

Even with Layer 4a + 4b, STW #2 still scales as `O(total_heap / W)` (~4 ms per 4M tracked objects at 8 threads, ~10 ms
at 10M objects). Can a pure C-extension eliminate the `O(total_heap)` sweep altogether?

We evaluated the pure-cext options:
1. **`PyRefTracer_SetTracer` allocation hook (candidate-set / generational):**
   - CPython exports `PyRefTracer_SetTracer`, which invokes a C callback on every `PyRefTracer_CREATE` /
     `PyRefTracer_DESTROY` event.
   - **Tradeoff:** Adds an indirect C callback on *every* Python object allocation and deallocation (including short-lived
     ints, strings, tuples, frames), which imposes a measurable 5-15% mutator throughput tax on allocation-heavy code
     and also collides with any user/profiler using `PyRefTracer`.
   - **Verdict:** **Not worth it for `paal/gc`** while parallel STW #2 page scanning achieves `< 5 ms` pauses at 4M
     objects with **0.0% mutator allocation overhead**.
2. **Page-age / dirty-page filtering (if heaps exceed ~10M+ objects):**
   - If a future workload has tens of millions of frozen/long-lived tracked objects (e.g. a 20M-object static knowledge
     graph), users can already call `gc.freeze()` (our sweeper skips frozen objects in 1 bit check), OR a future
     extension could record per-`mi_page_t` "all-marked-and-full" snapshots across cycles (only safe with write tracking
     or periodic full sweeps, since mutators can break a reference inside an old full page to form a cycle among old
     objects!). Because old objects can always form new cycles without allocating new pages, any generational skip
     requires either a write barrier (CPython patch territory) or periodic full sweeps.
   - Therefore, for the C-extension route, **Layer 4a (parallel STW #2 page scan) + Layer 4b (O(1) inline `ob_tid`
     verify) + Layer 4c (parallel concurrent mark)** represents the clean Pareto frontier: **zero mutator hot-path
     overhead**, **zero CPython patches**, and **sub-5-10 ms STW pauses even on multi-million-object heaps**.

---

## 8. Recommended Implementation & Rollout Order

| Step | Scope | Primary Metric / Gate |
|---|---|---|
| **Stage 0** *(done)* | Read-only recon probes + baseline measurements | Exact mimalloc walk (`bitmap_mismatch_pages == 0`), QSBR/pin/STW baselines |
| **Layer 1** *(done)* | 2-level 32B `MarkBitmap` + 18 safe walkers + LIFO DFS | `99.6%` mark coverage on 3.92M ASTs, 0 residual `ob_ref_shared`, 8-thread stress |
| **Layer 2** *(done)* | End-to-end `paal.gc.collect()` + Option (a) PEP 442 + `unique_id` | `left == 0` on all 16 workloads; `15.5x` STW reduction on 3.92M ASTs (`381 -> 24.6 ms`) |
| **Layer 4a + 4b** *(recommended next)* | Parallel STW #2 `SweepPool` (`<= 8` threads) + O(1) inline `ob_tid` verify | `paal_ast_corpus` total STW `24.6 ms -> < 8 ms` (~50x vs stock); `bench_real:*` `4-6x` vs stock |
| **Layer 3** | Background `paal-gc` daemon (`start`/`stop`/`stats`), adaptive trigger + backoff + duty-cycle pacer | Flat RSS on 30s multi-threaded cycle soak; p99/p99.9 mutator tail latency vs stock GC |
| **Layer 4c** *(optional)* | 3-level lock-free radix `MarkBitmap` + chunked work-stealing parallel mark (`<= 4-8` workers) | Concurrent mark speedup on 3.92M ASTs (`291 ms -> ~100 ms`), 8-thread contention stress |

Doing **Layer 4a + 4b before (or alongside) Layer 3** has a major practical advantage: Layer 3's live multi-threaded
tail-latency benchmark immediately showcases sub-5-8 ms STW pauses across both small and multi-million-object heaps, and
`SweepPool` + `CollectorContext` buffer reuse integrate cleanly into Layer 3's daemon lifecycle from day one.
