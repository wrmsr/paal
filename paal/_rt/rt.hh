#pragma once

#include "python.hh"

// Everything declared here is the extension's own (docs/56): hidden, so a call from one translation unit to another
// is a direct call, not one through the PLT - these are on the path of every Python call the generated code makes.
#pragma GCC visibility push(hidden)

// Fast initial-exec TLS model on Linux (one thread-pointer-relative load instead of __tls_get_addr).
#if defined(__linux__)
#define PAAL_TLS_FAST __attribute__((tls_model("initial-exec")))
#else
#define PAAL_TLS_FAST
#endif


// === Code state, compile queues & runtime state ===


#define PAAL_DEOPT_SITES 32

typedef enum {
    PAAL_CODE_COUNTING = 0,
    PAAL_CODE_QUEUED = 1,
    PAAL_CODE_DISABLED = 2,
    PAAL_CODE_FAILED = 3,
    PAAL_CODE_READY = 4,
} PaalCodeStatus;


// Where a compile request came from (docs/63): a weak reference to the frame's function and the two dicts' addresses,
// holding nothing of the frame alive. All null for a request made from outside the hook.
typedef struct {
    PyObject *function_ref;
    uintptr_t globals_addr;
    uintptr_t builtins_addr;
} PaalRequestOrigin;


typedef struct {
    PyCodeObject *code;
    PaalRequestOrigin origin;
} PaalCompileRequest;


// A FIFO of compile requests: a ring buffer of strong references.
typedef struct {
    PaalCompileRequest *buf;
    Py_ssize_t head;
    Py_ssize_t len;
    Py_ssize_t cap;
} PaalCodeQueue;


// Immutable (entry, sig) publication record for typed unboxed-int frameless entries. Allocated once per attach and
// retained in `PaalCodeState::retired_unboxed_targets` until the code object dies, so lock-free JIT callers reading
// `fast_unboxed_target` with acquire semantics always observe a consistent (entry, sig) pair with zero UAF/TSan risk.
typedef struct PaalUnboxedTarget {
    void *entry;
    uint64_t sig;
} PaalUnboxedTarget;


// Per-code runtime state hung off co_extra (docs/38): `status` and `entry` are accessed with acquire/release atomics;
// `counter`, `native_calls`, `tier_up_at`, `generation`, `deopts` with relaxed atomics. Multi-field updates hold the
// runtime lock.
typedef struct PaalCodeState {
    PyCodeObject *code;         // borrowed (freed with the code object via co_extra freefunc)
    int32_t framesize;          // co_framesize / co_nlocalsplus cached for frame push (docs/56)
    int32_t nlocalsplus;
    uint64_t counter;
    int status;                 // PaalCodeStatus (int-typed for atomic accessors)
    int32_t exact_args;         // co_argcount when plain exact positional args, else -1 (docs/69)
    int32_t direct_args;        // total pos+kwonly args when (CO_VARARGS|CO_VARKEYWORDS|CO_OPTIMIZED)==CO_OPTIMIZED, else -1
    PyObject *failure_reason;
    void *entry;
    void *direct;               // code's direct entry (docs/80), or nullptr
    void *frameless;            // code's frameless register-passing entry, or nullptr
    PaalUnboxedTarget *unboxed_target;      // code's typed unboxed-int frameless target, or nullptr
    void *fast_direct_entry;    // == entry iff READY && direct != nullptr && tier_up_at == 0 && live session, else nullptr
    void *fast_gen_entry;       // == entry iff READY && tier_up_at == 0 && live session, else nullptr
    void *fast_frameless_entry; // == frameless iff READY && frameless != nullptr && tier_up_at == 0 && live session (sync-await for coros)
    PaalUnboxedTarget *fast_unboxed_target; // == unboxed_target iff READY && unboxed_target != nullptr && tier_up_at == 0 && live session
    struct PaalCodeState *fast_prev;
    struct PaalCodeState *fast_next;
    int fast_linked;
    PyObject *code_mem;
    PyObject *metadata;
    uint64_t native_calls;
    uint64_t deopts;
    uint64_t generation;
    uint64_t tier_up_at;
    int tier_up_queued;
    int run_under_monitoring;
    uint32_t hookless_queued;
    PyObject **retired_code_mem;
    Py_ssize_t retired_code_mem_len;
    Py_ssize_t retired_code_mem_cap;
    PyObject **retired_metadata;
    Py_ssize_t retired_metadata_len;
    Py_ssize_t retired_metadata_cap;
    PaalUnboxedTarget **retired_unboxed_targets;
    Py_ssize_t retired_unboxed_targets_len;
    Py_ssize_t retired_unboxed_targets_cap;
    uint32_t deopt_site_off[PAAL_DEOPT_SITES];
    uint32_t deopt_site_n[PAAL_DEOPT_SITES];
    void *saved_entry;          // detached entry preserved across storm/dep recompile until attach or noop restore
    void *saved_direct;
    void *saved_frameless;
    PaalUnboxedTarget *saved_unboxed_target;
    uint64_t *active_dep_valid; // &PaalDepBlock::valid for the active compile (kept alive by metadata/retired_metadata)
    uint64_t deopts_at_attach;  // deopts snapshot when active entry was attached (for delta storm & queue priority)
    uint64_t detached_calls;    // calls observed while temporarily detached awaiting recompile (for queue priority)
    int64_t deopt_window_start_ns;  // monotonic ns at start of active rate-aware storm window (0 = unset)
    uint64_t deopt_window_base;     // deopts count at start of active rate-aware storm window
    int64_t last_storm_ns;          // monotonic ns of last storm trigger (resets storm_recompiles after cooldown)
    uint32_t storm_recompiles;      // consecutive storm-triggered recompiles within cooldown (drives backoff)
    uint32_t detached_for_storm;    // non-zero if current detachment was triggered by a storm (not DepSet invalidation)
    uint8_t self_code;              // 0 = unchecked, 1 = self-accel eligible compiler code, 2 = ineligible
} PaalCodeState;


typedef struct PaalRtState {
    int installed;
    PyInterpreterState *interp;
    _PyFrameEvalFunction previous_eval_frame;
    uint64_t generation;
    uint64_t reuse_from;        // first session of the engine now installed (fresh resets it)
    PaalCodeQueue compile_queue;
    PaalCodeQueue tier_up_queue;
    PaalCodeQueue self_compile_queue;
    PaalCodeQueue self_tier_up_queue;
    int tier_up_streak;
    int self_tier_up_streak;
    int self_user_streak;
    uint64_t threshold;
    uint64_t effective_threshold;  // dynamic queue-backpressure threshold (== threshold while compile_queue <= 64)
    uint64_t self_threshold;       // call threshold for self-accel compiler code
    uint64_t self_max_bytecode;    // max co_code byte length for live self-compile (0 = unlimited)
    int self_interleave;           // 0 = strict user-first; K > 0 = serve 1 self compile after K user compiles
    void *self_prefixes;           // std::vector<std::string>* of eligible filename prefixes (owned, guarded by rt lock)
    int64_t storm_window_ns;       // max ns window for PAAL_DEOPT_STORM deopts to count as a storm (default 5s)
    int call_stats;
    PyTypeObject *code_memory_type;
    PyTypeObject *raw_words_type;
    PyTypeObject *profile_store_type;
    PyTypeObject *arena_type;
    PyObject *arena_init_str;
    // Hookless vectorcall mode (docs/74)
    int hookless;
    PyObject *monitoring_disable;
    PyMutex swap_mutex;
    PyObject *swap_pending;
    PaalRtState *next_active;
} PaalRtState;


PaalRtState *
paal_rt_get_state(PyObject *module);

// LOAD_ATTR sites taking the generic path, counted per (code, byte offset) while diagnostics ask for it (docs/50).
extern int paal_rt_diag_attr_misses;
extern uint64_t paal_rt_own_monitors;
void paal_rt_count_attr_miss(PyCodeObject *code, Py_ssize_t offset);


// === Direct frame evaluation, calls & generator resume ===


// Run a frame a jitted caller just pushed for a direct call: its native code when the eval-frame hook would run it,
// else _PyEval_EvalFrame (docs/45). Returns the result (new reference) or NULL with an exception set.
PyObject *
paal_rt_eval_pushed_frame(PyThreadState *tstate, _PyInterpreterFrame *frame);

// The same for a frame whose code state the caller's plan pinned (docs/54): no code-state lookup.
PyObject *
paal_rt_eval_pushed_frame_known(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *code_state);

// Direct-entry CALL / CALL_KW / unpacked *args vector / CALL_FUNCTION_EX from native code (docs/69).
PyObject *
paal_rt_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_rt_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_rt_call_vec(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *vec, int nargs);

PyObject *
paal_rt_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);

PyObject *
paal_rt_call_map_ctor(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *args_buf);

bool
paal_partial_setup(PyTypeObject *partial_type);

// Direct in-place generator/coroutine creation for a READY, unmonitored generator whose first opcode is
// RETURN_GENERATOR (skips temporary thread-frame push/copy/pop). Returns nullptr (no error, args untouched) on miss.
PyObject *
paal_rt_make_gen_direct_window(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    PyObject *defaults,
    Py_ssize_t missing,
    PaalCodeState *code_state
);

PyObject *
paal_rt_make_gen_direct_borrowed(
    PyThreadState *tstate,
    PyObject *func,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    PyObject *defaults,
    Py_ssize_t missing,
    PaalCodeState *code_state
);

// A suspended generator/coroutine whose code is compiled, resumed directly (docs/72).
#define PAAL_GEN_NOT_TAKEN (-2)
int
paal_rt_gen_resume(PyThreadState *tstate, PyGenObject *gen, PyObject *arg, PyObject **out);


// === HIR direct entries & lazy spliced-callee frame management ===


PyObject *
paal_hir_direct_deopt(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *code_state);

void
paal_hir_direct_leave(PyThreadState *tstate, _PyInterpreterFrame *frame);

PyObject *
paal_hir_gen_ended(PyThreadState *tstate, PyGenObject *gen, PaalCodeState *code_state, PyObject *result);

int
paal_hir_send_ended(
    PyThreadState *tstate,
    PyGenObject *gen,
    PaalCodeState *code_state,
    PyObject *result,
    PyObject **out
);

void
paal_hir_note_resume(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PaalCodeState *callee_state,
    uint32_t callee_offset
);

_PyInterpreterFrame *
paal_hir_push_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *prev,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape
);

int
paal_hir_leave_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    uintptr_t entry_breaker,
    int flags
);

void
paal_hir_own_pushed(
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee
);

PyObject *
paal_hir_finish_pushed(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    PyObject *result,
    int pops,
    const int64_t *next_offsets,
    int flags
);

void
paal_hir_frameless_push_deopt(
    PyThreadState *tstate,
    PyObject *func,
    _PyStackRef *vals,
    uint64_t shape,
    int64_t next_offset,
    _PyStackRef pending_drop
);

PyObject *
paal_hir_frameless_finish(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller);

uint64_t
paal_hir_deopt_vm(
    const void *table_ptr,
    const uint8_t *fp,
    const uint64_t *reg_save,
    uint32_t site_id
);


// === Monitoring, bytecode & inline frame-push helpers ===


bool
paal_rt_code_monitored(PyInterpreterState *interp, PyCodeObject *code);

int
paal_rt_frame_wants_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame);


// A frame's bytecode (docs/56): index 0 is co_code_adaptive directly without loading the TLBC table.
static inline _Py_CODEUNIT *
paal_frame_bytecode(_PyInterpreterFrame *frame, PyCodeObject *code)
{
    if (frame->tlbc_index == 0) {
        return _PyCode_CODE(code);
    }
    return reinterpret_cast<_Py_CODEUNIT *>(_PyCode_GetTLBCArray(code)->entries[frame->tlbc_index]);
}


// Whether a function is called by pushing its frame: default _PyFunction_Vectorcall or paal's hookless entry (docs/72, 74).
extern vectorcallfunc paal_default_function_vectorcall;

PyObject *
paal_vectorcall_entry(PyObject *func, PyObject *const *args, size_t nargsf, PyObject *kwnames);

static inline bool
paal_function_is_plain(PyObject *func)
{
    vectorcallfunc vc = reinterpret_cast<PyFunctionObject *>(func)->vectorcall;
    return vc == paal_default_function_vectorcall || vc == paal_vectorcall_entry;
}


// _PyFrame_PushUnchecked and _PyFrame_Initialize, transcribed (pycore_interpframe.h, 3.15.3; docs/56).
static inline _PyInterpreterFrame *
paal_frame_push(
    PyThreadState *tstate,
    _PyStackRef func,
    PyCodeObject *code,
    int framesize,
    int nlocalsplus,
    int null_locals_from,
    _PyInterpreterFrame *previous
) {
    _PyInterpreterFrame *frame = reinterpret_cast<_PyInterpreterFrame *>(tstate->datastack_top);
    tstate->datastack_top += framesize;
    frame->previous = previous;
    frame->f_funcobj = func;
    frame->f_executable = PyStackRef_FromPyObjectNew(reinterpret_cast<PyObject *>(code));
    PyFunctionObject *func_obj = reinterpret_cast<PyFunctionObject *>(PyStackRef_AsPyObjectBorrow(func));
    frame->f_builtins = func_obj->func_builtins;
    frame->f_globals = func_obj->func_globals;
    frame->f_locals = nullptr;
    frame->stackpointer = frame->localsplus + nlocalsplus;
    frame->frame_obj = nullptr;
    if (reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index == 0) {
        frame->instr_ptr = _PyCode_CODE(code);
        frame->tlbc_index = 0;
    }
    else {
        _PyFrame_InitializeTLBC(tstate, frame, code);
    }
    frame->return_offset = 0;
    frame->owner = FRAME_OWNED_BY_THREAD;
    frame->visited = 0;
#ifdef Py_DEBUG
    frame->lltrace = 0;
#endif
    for (int i = null_locals_from; i < nlocalsplus; i++) {
        frame->localsplus[i] = PyStackRef_NULL;
    }
    return frame;
}

#pragma GCC visibility pop
