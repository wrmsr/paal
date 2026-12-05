# Codebase-Wide Global State Audit (`paal` + `paal._rt`)

> [!NOTE]
> Read-only audit of all global, static, thread-local, context-local, cache, and C++ `_rt` state across `paal/` (excluding `tests/` and `tools/bench_real/workloads/`). Evaluated against the target architecture: **a single global `JitRuntime` instance**, plus **true global shareable caches**.

## Architectural Overview

Today, runtime state is split across:
1. One intended Python anchor (`_RUNTIME: JitRuntime`) and one CPython module-state struct (`PaalRtState`),
2. **~12 scattered Python runtime/session/registry globals** sitting alongside `_RUNTIME`,
3. **7 Python/C++ thread-local slots** (plus 2 `ContextVar`s in `utils`),
4. **2 executable-stub / raw-buffer runtime clusters** (`llpy`, `entries`, `rote/stubs`) whose addresses are baked directly into native code,
5. **~30 C++ file-scope/local static variables** in `paal/_rt/`, and
6. **~25 shareable memoization caches & import-time registries**.

```mermaid
flowchart TD
    subgraph Intended["Intended Central Anchor"]
        JR["_RUNTIME: JitRuntime (runtime.py)"]
        PR["PaalRtState (rt.hh module state)"]
    end

    subgraph PyMutable["Scattered Python Runtime Globals"]
        API["api.py: _default_*, _session_engine"]
        ENG["engines.py: _MADE (HirEngine, RoteEngine)"]
        HL["hookless.py: _active + OWN_MONITORING"]
        CD["codedicts.py: _CODE_DICTS, _MODULES_BY_DICT"]
        VW["vault/worker.py: _ACTIVE_POOLS + atexit"]
        DG["diag.py: os.environ"]
    end

    subgraph NativePinned["Native-Pinned Buffers & Stubs"]
        LLPY["llpy/stubs.py: STUBS + compiler.py pins"]
        LLBUF["llpy/lib: _ABSENT_KEY_CACHE + 6 typechecks bufs"]
        ENT["entries.py: _LAYOUT, _STUBS + stubs_cache.py"]
        RST["rote/stubs.py: _made, _keep"]
    end

    subgraph CppGlobals["C++ _rt File-Scope Globals"]
        CS["codestate.cc & eval.cc: locks, active list, fast list, st_head, ivers"]
        WT["watches.cc & noted_types.cc: dict/type/func watchers, noted_types, abc_sga"]
        CM["codememory.cc: code arena chunks & mutex"]
        CC["calls.cc, rt.cc, helpers.cc, plans.cc: caches, attr_misses, probed ptrs"]
    end

    subgraph TLS["Thread-Local / Context-Local"]
        PTLS["Python TLS: _WORKER_TLS, _SCRATCH_TLS, textstage._tls, RelocWorkerPool._local"]
        CTLS["C++ TLS: paal_rt_tls_disabled, paal_tls_virt_pool, paal_tls_frameless_deopt"]
    end

    API --> JR
    API --> ENG
    API --> HL
    JR --> CD
    JR --> PR
    PR --- CS
    CS --- WT
    LLPY --- LLBUF
    ENT --- LLPY
```

---

## 1. Central Runtime Anchors (Already Present)

### Python: `_RUNTIME: JitRuntime`
- [`runtime.py`](file:///work/git/paal/runtime.py#L617) — `_RUNTIME: JitRuntime = JitRuntime()`
- **Already owns:**
  - Active engine pointer (`_engine: Engine | None`)
  - Per-code weak identity maps (`_failures: CodeMap[CompileFailure]`, `_compiled_metadata: CodeMap[Mapping]`)
  - Compile thread pool & ephemeral scratch runners (`_threads`, `_thread`, `_runners`, `_stop_event`, `_lock`, `_workers`)
  - Counters & hookless swap stats (`_busy`, `_swaps`, `_swapped`, `_compiles`, `_optimized`)
  - Trace observers (`_trace_listeners: tuple[TraceListener, ...]`)
  - Process shutdown guard (`_atexit_registered`, registering `atexit.register(self._shutdown_at_exit)` on [`runtime.py`](file:///work/git/paal/runtime.py#L588))

### C++: `PaalRtState` (CPython Module State)
- [`rt.hh`](file:///work/git/paal/_rt/rt.hh#L96-L114), initialized in [`rt.cc`](file:///work/git/paal/_rt/rt.cc#L1490-L1538) via `PyModuleDef.m_size = sizeof(PaalRtState)`
- **Already owns:** `installed`, `interp`, `previous_eval_frame`, `generation`, `reuse_from`, `compile_queue`, `tier_up_queue`, `tier_up_streak`, `threshold`, `call_stats`, `code_memory_type`, `hookless`, `monitoring_disable`, `swap_mutex`, `swap_pending`, `next_active`.

---

## 2. Truly Global Mutable Python State (Outside `JitRuntime`)

### 2A. Session, Policy, Engine & Coordinator State *(Prime Candidates to Fold into `JitRuntime`)*

| Symbol | Location | Type / Shape | Role & Mutability |
| :--- | :--- | :--- | :--- |
| `_default_engine` | [`api.py`](file:///work/git/paal/api.py#L67-L78) | `str \| None` | Process-wide test-harness override for `install(engine=None)`. |
| `_default_hookless` | [`api.py`](file:///work/git/paal/api.py#L83-L88) | `bool` | Process-wide test-harness override for `install(hookless=None)`. |
| `_default_direct_entries` | [`api.py`](file:///work/git/paal/api.py#L92-L97) | `bool \| None` | Process-wide test-harness override for `install(direct_entries=None)`. |
| `_session_engine` | [`api.py`](file:///work/git/paal/api.py#L101-L151) | `list[str]` | Tracks last installed engine name across sessions to compute `fresh=True/False`. |
| `_MADE` | [`engines.py`](file:///work/git/paal/engines.py#L57-L77) | `dict[str, Engine]` | Singleton engine instances (`HirEngine`, `RoteEngine`). **Stateful:** `HirEngine` holds `direct_entries`, `compiled`, `by_tier`, `hints`, `refused`, `errors`, `_waiting_lock`, `_waiting: CodeMap`, `_splicers: CodeMap` ([`engine.py`](file:///work/git/paal/hir/runtime/engine.py#L142-L162)); `RoteEngine` holds `looks` ([`engine.py`](file:///work/git/paal/rote/engine.py#L73-L76)). |
| `_active` | [`hookless.py`](file:///work/git/paal/hookless.py#L37-L78) | `list[bool]` | Tracks whether hookless `sys.monitoring` (`OPTIMIZER_ID`) is active; mutates process-wide `sys.monitoring` tool/callbacks. |
| `OWN_MONITORING` | [`decoding.py`](file:///work/git/paal/bytecode/decoding.py#L106) | `dict[int, int]` | Monitoring event mask owned by paal itself; mutated by `hookless.begin()` / `_release()` and read by `is_instrumented()`. |
| `_CODE_DICTS`, `_CODE_DICTS_LOCK` | [`codedicts.py`](file:///work/git/paal/codedicts.py#L60-L61) | `dict[int, list]`, `RLock` | Weak identity map of observed `(globals, builtins)` per code object, fed by `JitRuntime` compile requests. |
| `_MODULES_BY_DICT`, `_MODULES_INDEXED` | [`codedicts.py`](file:///work/git/paal/codedicts.py#L95-L96) | `dict[int, weakref]`, `list[int]` | Lazy reverse index of `id(mod.__dict__) -> weakref(mod)` against `sys.modules` (guarded by `_CODE_DICTS_LOCK`). |
| `_ACTIVE_POOLS`, `_POOLS_LOCK`, `atexit` | [`worker.py`](file:///work/git/paal/hir/vault/worker.py#L240-L260) | `list[RelocWorkerPool]`, `Lock` | Global registry of live vault reloc worker subprocess pools; unconditional `atexit.register(_cleanup_all_pools)` at module import time. |
| `_STUB_BUILD_LOCK` | [`stubs_cache.py`](file:///work/git/paal/hir/vault/stubs_cache.py#L64-L206) | `Lock` | Serializes **temporary monkeypatching** of `entries.assemble = _capture` ([`stubs_cache.py`](file:///work/git/paal/hir/vault/stubs_cache.py#L190-L206)) and directly mutates `entries._STUBS` ([`stubs_cache.py`](file:///work/git/paal/hir/vault/stubs_cache.py#L316-L339)). |
| `os.environ` (`PAAL_DIAG`, `PAAL_DUMP`, `PAAL_COMMENTS`) | [`diag.py`](file:///work/git/paal/diag.py#L107-L125) | Process env | Re-read on every `diag.get()` (per install / per compile). Docstring already notes this is temporary pending a structured config object. |

### 2B. Executable Stub Registries, Native-Pinned Memory & One-Shot Runtime Setup
> [!IMPORTANT]
> These hold raw addresses baked as immediates into JIT-compiled machine code (or C-side runtime setup). Because compiled native code can outlive a session (and other threads may still be executing it), their backing buffers and `CodeMemory` allocations are intentionally **process-immortal** unless native code lifetime is bounded to a runtime instance.

| Symbol | Location | Type / Shape | Role & Mutability |
| :--- | :--- | :--- | :--- |
| `STUBS`, `_LOAD_LOCK`, `_LOADED` | [`stubs.py`](file:///work/git/paal/llpy/stubs.py#L13-L45) | `StubRegistry`, `Lock`, `bool` | Process-wide registry & immortal `CodeMemory` cache for all `@mir_fn` stubs (`_def_fns`, `_def_specs`, `_fast`, `_fn_names`, `_compiled_mems`, `_in_flight`, `_lock` in [`compiler.py`](file:///work/git/paal/llpy/compiler.py#L1877-L1891)). |
| `_ABSENT_KEY_CACHE` | [`mappings.py`](file:///work/git/paal/llpy/lib/mappings.py#L119-L120) | `ctypes.c_uint64 * 8192` (64 KB) | Seqlock-protected mutable hash table written/read directly by compiled `ll_resolve_method` machine code. |
| `_PLAIN_CLASS_BUF`, `_ABC_SUBMETA_BUF`, `_ABC_YES_BUF`, `_ABC_NO_BUF`, `_ABC_GEN_BUF`, `_ABC_MUTEX_BUF` | [`typechecks.py`](file:///work/git/paal/llpy/lib/typechecks.py#L62-L74) | 6 `ctypes` buffers (~36 KB total) | Mutable direct-mapped `isinstance`/`issubclass`/ABC caches, generation word, and 1-byte `PyMutex` read/written directly by compiled native code. |
| `_LAYOUT`, `_LAYOUT_LOCK`, `_STUBS`, `_STUBS_LOCK` | [`entries.py`](file:///work/git/paal/hir/lowering/entries.py#L143-L156), [`entries.py`](file:///work/git/paal/hir/lowering/entries.py#L710-L747) | `list[Layout]`, `list[Stubs]`, 2 `Lock`s | Process-wide direct-entry & generator-resume native stubs (`CodeMemory`). Depends on `_rt.install()` having allocated `paal_rt_extra_index`. |
| `_lock`, `_made`, `_keep` | [`stubs.py`](file:///work/git/paal/rote/stubs.py#L149-L183) | `Lock`, `Stubs \| None`, `list[CodeMemory]` | Immortal native cold-path stubs (`rote_ran_out`, `rote_ask`) for the `rote` engine. |
| `_PINNED_FLOATS`, `_PINNED_CSTRS`, `_POOL_LOCK` | [`compiler.py`](file:///work/git/paal/llpy/compiler.py#L65-L93) | `dict[int, float]`, `dict[str, bytes]`, `Lock` | Process-lifetime constant pin pools whose raw addresses are baked into `llpy` stubs. |
| `_PINNED_CSTRS` | [`builtins.py`](file:///work/git/paal/llpy/lib/builtins.py#L103-L151) | `list[c_char_Array]` | 4 pinned NUL-terminated error message buffers referenced by address in `llpy` stubs. |
| `_OOM_MESSAGE` | [`mirlowering.py`](file:///work/git/paal/hir/lowering/mirlowering.py#L200) | `c_char_Array` | Pinned static C string buffer referenced by address in HIR OOM paths & vault loader. |
| `_abc_inited` | [`calls.py`](file:///work/git/paal/hir/lifting/calls.py#L277-L284) | `bool` | One-shot init flag triggering `_abc_shortcut()` → `_rt.abc_setup()` / `_rt.sga_setup()`. |
| `_partial_inited` | [`calls.py`](file:///work/git/paal/hir/lowering/calls.py#L59-L66) | `bool` | One-shot init flag triggering `_rt.partial_setup(functools.partial)`. |
| `_WARM_LOCK`, `_WARMED_BASE`, `_WARMED_LAYOUT`, `_WARMED_STUBS` | [`compiling.py`](file:///work/git/paal/hir/runtime/compiling.py#L566-L605) | `Lock`, 3 `bool`s | One-shot clean-thread warmup guard preventing compiler imports/tables from landing in scratch mimalloc segments. |

### 2C. Accidental / Side-Channel Global State *(Easy Local Cleanup)*

| Symbol | Location | Type / Shape | Issue |
| :--- | :--- | :--- | :--- |
| `_BEFORE` | [`call.py`](file:///work/git/paal/rote/uops/call.py#L46) | `WeakKeyDictionary[Site, Temp \| None]` | Module-global side-table solely used to hand one `Temp` from a call uop to `_CHECK_PERIODIC_AT_END` on the same `Site` instance. Could simply be a field on `Site`. |

### 2D. Non-JIT Utility & Tooling Globals

| Symbol | Location | Type / Shape | Notes |
| :--- | :--- | :--- | :--- |
| `OBJ_MARSHALER_MANAGER`, `_REGISTERED_OBJ_MARSHALERS_BY_TYPE` | [`marshal.py`](file:///work/git/paal/utils/marshal.py#L454), [`marshal.py`](file:///work/git/paal/utils/marshal.py#L838) | `ObjMarshalerManagerImpl`, `WeakKeyDictionary` | Generic utility singleton/registry (imported from `omcore`-style utils). |
| `NamedLogLevel._CACHE` | [`levels.py`](file:///work/git/paal/utils/logs/levels.py#L24) | `dict` (class attr) | Interning cache for `NamedLogLevel` instances. |
| `check`, `_CHECK_PROXY_FUNCTIONS` | [`check.py`](file:///work/git/paal/utils/check.py#L589-L617) | `Checks`, `dict` | Import-time proxy wiring + `Checks` singleton. |
| `_EXPECTED`, `_SETTLED_S`, `_STILL_COMPILING` | [`bench.py`](file:///work/git/paal/tools/bench.py#L523-L533) | `dict`, `dict`, `set` | CLI benchmark runner state (tools only). |
| `_WORKER_STATE`, `atexit.register` | [`bench_pyperf.py`](file:///work/git/paal/tools/bench_pyperf.py#L583-L766) | `dict`, 2 `atexit` hooks | Pyperf worker harness state (tools only). |
| `gc.callbacks` hooks | [`soak.py`](file:///work/git/paal/tools/soak.py#L320), [`profiling.py`](file:///work/git/paal/tools/bench_real/profiling.py#L157) | Process GC hook | Temporary instrumentation inside tools. |

---

## 3. Thread-Local & Context-Local State (Python + C++)

### Python `threading.local()` & `ContextVar`

| Symbol | Location | Mechanism | Stored Fields & Role |
| :--- | :--- | :--- | :--- |
| `_WORKER_TLS` | [`runtime.py`](file:///work/git/paal/runtime.py#L52) | `threading.local()` | `.in_worker`, `.scratch`, `.stage` — marks `paal-jit` compile threads so `is_stopping` works and worker resources stay per-thread. |
| `_SCRATCH_TLS` | [`clean.py`](file:///work/git/paal/clean.py#L72) | `threading.local()` | `.active: bool`, `.deferred: list` — identifies ephemeral `paal-scratch` threads and queues deferred clean-thread cache warmups. |
| `_tls` | [`textstage.py`](file:///work/git/paal/mir/textstage.py#L203-L213) | `threading.local()` | `.stage: TextStage \| None` — binds a compile thread to its `WorkerTextStage` subprocess (for `compile_workers > 0`). |
| `RelocWorkerPool._local` | [`worker.py`](file:///work/git/paal/hir/vault/worker.py#L217) | `threading.local()` (per-pool instance) | `.client: RelocWorkerClient` — per-thread relocatable QBE+ASM worker subprocess inside a vault `RelocWorkerPool`. |
| `mine` | [`soak.py`](file:///work/git/paal/tools/soak.py#L299) | `threading.local()` (function-local) | Tool-only soak runner state. |
| `_BINDINGS` | [`contextual.py`](file:///work/git/paal/utils/contextual.py#L37) | `contextvars.ContextVar` | Generic `utils` scoped context bindings. |
| `ContextVar` per scope class | [`inject.py`](file:///work/git/paal/utils/inject.py#L429) | `contextvars.ContextVar` | Generic `utils` DI scope storage. |

### C++ `thread_local` (`paal/_rt/`)

| Symbol | Location | Declaration | Role & Lifecycle |
| :--- | :--- | :--- | :--- |
| `paal_rt_tls_disabled` | [`eval.cc`](file:///work/git/paal/_rt/eval.cc#L26), [`eval.hh`](file:///work/git/paal/_rt/eval.hh#L50) | `constinit thread_local bool PAAL_TLS_FAST = false` | Fast per-thread bypass ("never JIT / never enqueue on this thread"); set by compile threads, scratch threads, and `graph_of`. |
| `paal_tls_virt_pool` | [`virtpool.cc`](file:///work/git/paal/_rt/virtpool.cc#L13-L75), [`virtpool.hh`](file:///work/git/paal/_rt/virtpool.hh#L81) | `constinit thread_local PaalVirtPool * PAAL_TLS_FAST = nullptr` | Per-thread scratch pool of short-lived virtual dicts & 1/2-tuples. **Backed by** a `PyCapsule` stored in `PyThreadState_GetDict()["_paal_virt_pool"]` so thread exit runs `paal_virt_pool_destroy`. |
| `paal_tls_frameless_deopt` | [`hir_frames.cc`](file:///work/git/paal/_rt/hir_frames.cc#L515) | `static thread_local std::vector<PaalSavedFrameless>` | Transient unwind stack populated as nested frameless HIR callees deopt, then drained by `paal_hir_frameless_finish` on the outermost framed caller. |

---

## 4. Shareable Global Caches & Import-Time Registries *(Separately Categorized)*

### 4A. True Shareable Memoization Caches *(Deterministic / Process-Constant)*

These are pure memoizations of static tables, immutable process addresses, or code-object hashes. Safe to share globally across any runtime instance.

| Symbol / Function | Location | Backing Structure | What It Caches |
| :--- | :--- | :--- | :--- |
| `_SYMBOL_CACHE`, `_RESOLVE_STUB` | [`symbols.py`](file:///work/git/paal/symbols.py#L28), [`symbols.py`](file:///work/git/paal/symbols.py#L59) | `dict[str, int]`, lazy fn ptr | `dlsym` addresses of exported CPython C symbols + lazy import of `llpy.stubs.resolve_stub`. |
| `_INLINE_AST_CACHE`, `_INLINE_AST_LOCK` | [`compiler.py`](file:///work/git/paal/llpy/compiler.py#L133-L134) | `dict[FunctionType, ast.FunctionDef]`, `Lock` | Parsed ASTs for `@mir_inline` helper functions (clean-thread warmed). |
| `_RESOLVED_C_SYMS` | [`compiler.py`](file:///work/git/paal/llpy/compiler.py#L256) | `dict[str, int]` | Resolved C symbol addresses for `llpy` compiler (parallels `symbols._SYMBOL_CACHE`). |
| `_SHAPES` | [`leaves.py`](file:///work/git/paal/hir/lifting/leaves.py#L146) | `dict[str, LeafShape \| None]` | Derived HIR leaf shapes from static bytecode `OpInfo` + oparg (clean-thread warmed). |
| `_INDEXES` | [`encoding.py`](file:///work/git/paal/asm/amd64/encoding.py#L209) | `dict[str, _Index]` | Lazy per-mnemonic amd64 operand dispatch table (clean-thread warmed). |
| `_LFLAG` | [`lea.py`](file:///work/git/paal/qbe/amd64/lea.py#L39) | `tuple[bool, ...]` | Lazy boolean flag table derived from `amd64_op()`. |
| `_LOADED_BACKEND_ARCHES`, `_BACKEND_LOAD_LOCK` | [`backend.py`](file:///work/git/paal/mir/backend.py#L111-L112) | `set[str]`, `Lock` | One-shot lazy import guard for `qbe` + `asm` per architecture. |
| `_DIGEST_CACHE`, `_DIGEST_LOCK` | [`keys.py`](file:///work/git/paal/hir/vault/keys.py#L24-L25) | `WeakKeyDictionary[CodeType, bytes]`, `Lock` | Content-addressed SHA digest of immutable `PyCodeObject`s (clean-thread warmed). |
| `_CACHED` | [`epoch.py`](file:///work/git/paal/hir/vault/epoch.py#L39-L173) | `tuple[str, Mapping] \| None` | Process-lifetime compiler source tree + runtime ABI epoch hash. |
| `object_layout`, `array_layout`, `bytearray_layout` | [`layout.py`](file:///work/git/paal/cpy/layout.py#L186-L328) | `@functools.cache` | Immutable CPython 3.15.2 struct offset dataclasses from `_rt`. |
| `amd64_op`, `t_amd64_*`, `t_arm64*`, `rv64_op`, `t_rv64` | [`amd64/targ.py`](file:///work/git/paal/qbe/amd64/targ.py#L39-L103), [`arm64/targ.py`](file:///work/git/paal/qbe/arm64/targ.py#L73-L86), [`rv64/targ.py`](file:///work/git/paal/qbe/rv64/targ.py#L36-L61) | `@functools.cache` | Static QBE target & opcode descriptors. |
| `analysis`, `families`, `forms` | [`dsl.py`](file:///work/git/paal/rote/dsl.py#L62-L96) | `@functools.cache` | Static parsed CPython bytecode specialization DSL tables. |
| `_read_asset` | [`html.py`](file:///work/git/paal/viz/html.py#L26) | `@functools.cache` | Static HTML/CSS/JS files for `paal.viz`. |
| `_INJECTION_INSPECTION_CACHE` | [`injectinspect.py`](file:///work/git/paal/utils/injectinspect.py#L27) | `WeakKeyDictionary` | Signature inspection cache for `utils.inject`. |

#### Two Borderline Caches Worth Flagging
1. **`_LIVE_HELPERS_CACHE` + `_LIVE_HELPERS_LOCK`** ([`loader.py`](file:///work/git/paal/hir/vault/loader.py#L108-L147)): Keyed by `(arch, direct_entries, store.epoch_dir, read_only)` and stores a `SymbolTable` or `CachingSymbolTable` (which holds a reference to `store` and populates `entry_stubs`). Because entries retain a `DiskCacheStore` handle and stub addresses, this sits on the boundary between a shareable cache and engine/vault state — better owned by `CachingHirEngine` (or `JitRuntime`) than an unbounded module dict.
2. **`is_debugger_attached`** ([`debug.py`](file:///work/git/paal/utils/debug.py#L10-L11)): Uses `@cached_nullary`, so it permanently latches whether a debugger was attached at the first call.

### 4B. Import-Time Static Registries *(Written Only During Module Import)*
- [`rules.py`](file:///work/git/paal/hir/lowering/rules.py#L412) `RULES` (`@lowers` decorator)
- [`probes.py`](file:///work/git/paal/hir/profiling/probes.py#L83) `_KINDS` (`@kind` decorator)
- [`store.py`](file:///work/git/paal/hir/profiling/store.py#L23-L38) `_PROBE_IDS` (pre-seeded with the 5 probes; lazily assigns an int id if a new probe name ever appears)
- [`site.py`](file:///work/git/paal/rote/site.py#L350) `UOPS` (`@uop` decorator)
- [`engines.py`](file:///work/git/paal/engines.py#L52) `_ENGINES` (static name → `module:cls` map)

---

## 5. C++ `_rt` Globals & Statics (Complete Inventory)

Every non-const global / `static` variable across all 11 `.cc` and 13 `.hh` files in `paal/_rt/`.

### 5A. Runtime Session, Hook, Lock & Fast-Path Control Globals *(Outside `PaalRtState`)*

| Symbol | File & Line | Type | Role & Sync |
| :--- | :--- | :--- | :--- |
| `paal_rt_lock` | [`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L15) | `static PyThread_type_lock` | Global runtime mutex (lazily allocated in `PyInit__rt`). Guards install/uninstall, queues, and multi-field `PaalCodeState` updates. |
| `paal_rt_active_states` | [`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L16) | `PaalRtState *` | Linked list head of currently installed `PaalRtState` sessions. |
| `paal_rt_hot_state` | [`eval.cc`](file:///work/git/paal/_rt/eval.cc#L23) | `PaalRtState *` | Lock-free published pointer to the active `PaalRtState` for the eval-frame hook hot path (release/acquire atomics). |
| `paal_rt_extra_index` | [`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L28) | `Py_ssize_t` | Process-wide `co_extra` slot index from `PyUnstable_Eval_RequestCodeExtraIndex(paal_rt_free_code_state)` (allocated once at first install). |
| `paal_rt_generation_counter` | [`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L29) | `uint64_t` | Monotonic session counter incremented on every `install()`. |
| `paal_rt_live_generation` | [`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L19) | `uint64_t` | Active session generation (0 when uninstalled); checked by native code / direct entries. |
| `paal_fast_list_mutex`, `paal_fast_states_head` | [`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L17-L18) | `static PyMutex`, `static PaalCodeState *` | Intrusive doubly-linked list of all `PaalCodeState`s with live `fast_{direct,gen,frameless}_entry` pointers (cleared on uninstall/session switch). |
| `paal_st_head`, `paal_st_expected_head`, `paal_st_worker_count` | [`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L21-L23) | `uintptr_t`, `uintptr_t`, `Py_ssize_t` | Single-threaded fast-path tracking against `interp->threads.head` (refreshed when worker thread count changes). |
| `paal_rt_own_monitors` | [`eval.cc`](file:///work/git/paal/_rt/eval.cc#L28) | `uint64_t` | Bitmask of `sys.monitoring` tool/event bits owned by paal (hookless mode). |
| `paal_rt_clean_ivers`, `paal_rt_monitored_ivers` | [`eval.cc`](file:///work/git/paal/_rt/eval.cc#L34-L35) | `uintptr_t`, `uintptr_t` | Cached clean vs. monitored CPython `instrumentation_version` fast-path values. |

### 5B. Process-Wide CPython Watcher Registries, Noted Types & ABC/SGA State
> [!NOTE]
> All five structures below are **allocated once and intentionally never freed** because CPython dict/type/function watchers and native feedback paths can fire until interpreter exit.

| Symbol | File & Line | Type | Role & Sync |
| :--- | :--- | :--- | :--- |
| `paal_global_watcher_id`, `paal_global_watch` + local `static PyMutex once` | [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L151-L152), [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L364-L369) | `static int`, `static PaalGlobalWatch *` | Registers one process-wide `PyDict_AddWatcher`; holds 4096-bit atomic bloom filter, `PyMutex`, and `unordered_map<PyObject*, PaalWatchedDict>` invalidating global cells & dep blocks. |
| `paal_type_watcher_id`, `paal_type_watch` + local `static PyMutex once` | [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L402-L403), [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L431-L436) | `static int`, `static PaalTypeWatch *` | Registers one `PyType_AddWatcher`; `PyMutex` + `unordered_map<PyTypeObject*, unordered_set<uint64_t*>>` for dep block invalidation. |
| `paal_func_watcher_id`, `paal_func_watch` + local `static PyMutex once` | [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L404-L405), [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L477-L483) | `static int`, `static PaalFuncWatch *` | Registers one `PyFunction_AddWatcher`; `PyMutex` + `unordered_map<PyFunctionObject*, unordered_set<uint64_t*>>` + relaxed `count` gate. |
| `paal_noted_types` + local `static PyMutex once` | [`noted_types.cc`](file:///work/git/paal/_rt/noted_types.cc#L49), [`noted_types.cc`](file:///work/git/paal/_rt/noted_types.cc#L59) | `static PaalNotedTypes *` | Type address → `{strong, weak, immortal}` map + `unsettled`/`garbage` vectors (`PyMutex` taken with `_Py_LOCK_DONT_DETACH`). Keeps weakrefs to types recorded by native feedback probes. |
| `paal_abc_sga_state`, `paal_abc_setup_mutex` | [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L735-L738) | `static PaalAbcSgaState`, `static PyMutex` | One-time pinned pointers/versions for `abc.ABCMeta`, `_abc` invalidation counter (pins `_abc` module forever), and `typing._SpecialGenericAlias` — read directly by `llpy/lib/typechecks.py` stubs. |

### 5C. Executable Code Memory Arena Allocator

| Symbol | File & Line | Type | Role & Sync |
| :--- | :--- | :--- | :--- |
| `paal_code_arena_mutex` | [`codememory.cc`](file:///work/git/paal/_rt/codememory.cc#L99) | `static PyMutex` | Guards 2 MiB RX code arena chunks. |
| `paal_code_chunks` | [`codememory.cc`](file:///work/git/paal/_rt/codememory.cc#L100) | `static std::vector<PaalCodeChunk> *` | Never-freed list of 2 MiB mmap'd executable chunks (sub-allocated in 64 B units; individual allocations are recycled on `CodeMemory` dealloc). |
| `paal_code_forced` | [`codememory.cc`](file:///work/git/paal/_rt/codememory.cc#L101) | `static int` | One-time probe result (`-1` unprobed, `1` `/proc/self/mem` forced writes work, `0` page-flipping fallback). |
| `paal_code_arena_off` | [`codememory.cc`](file:///work/git/paal/_rt/codememory.cc#L102) | `static std::atomic<int>` | Latch disabling arena allocations if a forced write fails post-probe (e.g., child without `/proc`). |

### 5D. Runtime Caches & Diagnostic State

| Symbol | File & Line | Type | Role & Sync |
| :--- | :--- | :--- | :--- |
| `paal_dunder_call_cache` | [`calls.cc`](file:///work/git/paal/_rt/calls.cc#L84) | `static PaalDunderCallEntry[64]` | 64-entry seqlock direct-mapped cache (`tp -> __call__` function + `tp_version_tag`) for callable heap instances. *(Shareable cache.)* |
| `paal_rt_diag_attr_misses` | [`rt.cc`](file:///work/git/paal/_rt/rt.cc#L303) | `int` | Flag toggled by `_rt.set_diagnostics(attr_misses=...)`. |
| `paal_rt_attr_miss_counts` | [`rt.cc`](file:///work/git/paal/_rt/rt.cc#L304) | `static PyObject *` (`dict`) | Lazily CAS-allocated `dict[(code, offset), int]` (keeps strong refs to counted code objects until `get_attr_misses(reset=True)`!). |

### 5E. One-Time Probed CPython Internals *(Effectively Shareable Process-Constant Caches)*

| Symbol | File & Line | Type | What It Captures |
| :--- | :--- | :--- | :--- |
| `paal_deopt_sentinel_storage` | [`eval.cc`](file:///work/git/paal/_rt/eval.cc#L19) | `PyObject` | Unique process-constant sentinel address returned by native code on deopt. |
| `paal_default_function_vectorcall` | [`calls.cc`](file:///work/git/paal/_rt/calls.cc#L29) | `vectorcallfunc` | Default `PyFunctionObject->vectorcall` probed once at `_rt` module exec. |
| `paal_slot_tp_call`, `paal_name_call` | [`calls.cc`](file:///work/git/paal/_rt/calls.cc#L33-L34) | `static ternaryfunc`, `static PyObject *` | CPython's internal `slot_tp_call` + interned `"__call__"` probed once at module exec. |
| `paal_partial_type`, `paal_partial_{func,args,kw}_off` | [`calls.cc`](file:///work/git/paal/_rt/calls.cc#L1276-L1279) | `static PyTypeObject *`, 3 `static Py_ssize_t` | `functools.partial` type + member offsets discovered once on first `_rt.partial_setup()`. |
| `paal_object_setattr`, `paal_slot_tp_setattro` | [`helpers.cc`](file:///work/git/paal/_rt/helpers.cc#L213-L214) | `static PyObject *`, `static setattrofunc` | `object.__setattr__` descriptor + CPython's internal `slot_tp_setattro` probed once. |
| `paal_instance_dict_getter` | [`plans.cc`](file:///work/git/paal/_rt/plans.cc#L637) | `static getter` | CPython's internal `subtype_dict` getter probed once on first `plan_own_value()`. |
| `entries[]` (helpers table), `paal_rt_module`, `paal_code_memory_spec` | [`helpers.cc`](file:///work/git/paal/_rt/helpers.cc#L1005), [`rt.cc`](file:///work/git/paal/_rt/rt.cc#L1614), [`codememory.cc`](file:///work/git/paal/_rt/codememory.cc#L643) | Static `const` / CPython module defs | Immutable CPython extension metadata & static helper address table. |

### 5F. C++ `thread_local` Globals
*(Listed in Section 3: `paal_rt_tls_disabled`, `paal_tls_virt_pool`, `paal_tls_frameless_deopt`.)*

### 5G. Process-Wide CPython Hooks Installed by `paal`
- `_PyInterpreterState_SetEvalFrameFunc(interp, paal_eval_frame)` ([`rt.cc`](file:///work/git/paal/_rt/rt.cc#L149)) — uninstalled on `uninstall()`.
- `PyUnstable_Eval_RequestCodeExtraIndex(paal_rt_free_code_state)` ([`codestate.cc`](file:///work/git/paal/_rt/codestate.cc#L172)) — permanent for process lifetime.
- `PyDict_AddWatcher`, `PyType_AddWatcher`, `PyFunction_AddWatcher` ([`watches.cc`](file:///work/git/paal/_rt/watches.cc#L369), [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L436), [`watches.cc`](file:///work/git/paal/_rt/watches.cc#L483)) — permanent for process lifetime.
- `sys.monitoring.use_tool_id(OPTIMIZER_ID, 'paal')` ([`hookless.py`](file:///work/git/paal/hookless.py#L51)) — released on `uninstall()`.
- `atexit.register`: [`runtime.py`](file:///work/git/paal/runtime.py#L588) (`JitRuntime._shutdown_at_exit`) and [`worker.py`](file:///work/git/paal/hir/vault/worker.py#L260) (`_cleanup_all_pools`).

---

## 6. Gap Analysis Toward "Single `JitRuntime` + Shareable Caches"

| Tier | Items | Assessment |
| :--- | :--- | :--- |
| **Tier 1 — Cleanly foldable into `JitRuntime` now** | `api.py` (`_default_*`, `_session_engine`), `engines.py` (`_MADE` → owned per `JitRuntime`), `hookless.py` (`_active` + `OWN_MONITORING`), `codedicts.py` (`_CODE_DICTS`, `_MODULES_BY_DICT`), `vault/worker.py` (`_ACTIVE_POOLS` + `atexit`), `vault/loader.py` (`_LIVE_HELPERS_CACHE`), `diag.py` (structured config on `JitRuntime`), `rote/uops/call.py` (`_BEFORE` → attribute on `Site`). | Straightforward ownership cleanup: removes almost all scattered mutable Python globals and makes session/engine/worker lifecycle live in one place. |
| **Tier 2 — Requires a deliberate lifetime decision** | `llpy/stubs.py` (`STUBS`), `entries.py` (`_LAYOUT`, `_STUBS` + `stubs_cache.py` monkeypatch), `rote/stubs.py` (`_made`, `_keep`), `llpy/lib` raw ctypes cache buffers (`_ABSENT_KEY_CACHE`, 6 `typechecks.py` bufs), `llpy` pinned float/cstr pools, `hir/runtime/compiling.py` (`_WARMED_*`), `_abc_inited` / `_partial_inited`. | These are either **process-immortal native code/data** (safe to treat as a single process-wide "native support / stub cache" layer, since addresses are baked into machine code and CPython itself is single-process) or **owned by `JitRuntime`** if `JitRuntime` is the sole process singleton and owns stub materialization. Note: eliminating `stubs_cache.py`'s monkeypatch of `entries.assemble` is a clean win regardless. |
| **Tier 3 — C++ `_rt` consolidation** | Session/control globals in `codestate.cc` / `eval.cc` / `rt.cc` (`paal_rt_diag_attr_misses`, `paal_rt_attr_miss_counts`, `paal_rt_own_monitors`, `paal_rt_clean_ivers`, `paal_rt_monitored_ivers`, `paal_st_*`, `paal_fast_states_head`) vs. truly process-immortal C++ infrastructure (`paal_code_chunks`, watchers, `paal_noted_types`, `paal_rt_extra_index`, probed CPython pointers). | Moving the session/diagnostic globals into `PaalRtState` (or a single C++ `PaalGlobalRuntime` struct mirrored by `JitRuntime`) leaves only the irreducible CPython-lifetime watchers, arena, probed pointers, and the 3 fast `thread_local`s. |
| **Tier 4 — Keep as-is (true shareable caches & static tables)** | All items in Section 4A (minus `_LIVE_HELPERS_CACHE`) and 4B, plus `paal_dunder_call_cache` and C++ probed CPython pointers in 5E. | Pure deterministic caches / immutable import-time registries; zero session coupling. |
