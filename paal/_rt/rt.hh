#pragma once

#include "python.hh"

// Fast initial-exec TLS model on Linux (one thread-pointer-relative load instead of __tls_get_addr).
#if defined(__linux__)
#define RT_TLS_FAST __attribute__((tls_model("initial-exec")))
#else
#define RT_TLS_FAST
#endif


namespace rt {


// === Code state, compile queues & runtime state ===


inline constexpr int DEOPT_SITES = 32;

enum CodeStatus {
    CODE_COUNTING = 0,
    CODE_QUEUED = 1,
    CODE_DISABLED = 2,
    CODE_FAILED = 3,
    CODE_READY = 4,
};


// Where a compile request came from (docs/63): a weak reference to the frame's function and the two dicts' addresses,
// holding nothing of the frame alive. All null for a request made from outside the hook.
struct RequestOrigin {
    PyObject *function_ref;
    uintptr_t globals_addr;
    uintptr_t builtins_addr;
};


struct CompileRequest {
    PyCodeObject *code;
    RequestOrigin origin;
};


// A FIFO of compile requests: a ring buffer of strong references.
struct CodeQueue {
    CompileRequest *buf;
    Py_ssize_t head;
    Py_ssize_t len;
    Py_ssize_t cap;
};


// Immutable (entry, sig) publication record for typed unboxed-int frameless entries. Allocated once per attach and
// owned by `CodeState::owned_unboxed_target` until superseded (reclaimed via Design A QSBR + frameless zero-epoch)
// or the code object dies, so lock-free JIT callers reading `fast_unboxed_target` with acquire semantics always
// observe a consistent (entry, sig) pair with zero UAF/TSan risk.
struct UnboxedTarget {
    void *entry;
    uint64_t sig;
};


// Per-code runtime state hung off co_extra (docs/38): `status` and `entry` are accessed with acquire/release atomics;
// `counter`, `native_calls`, `tier_up_at`, `generation`, `deopts` with relaxed atomics. Multi-field updates hold the
// runtime lock.
struct CodeState {
    PyCodeObject *code;         // borrowed (freed with the code object via co_extra freefunc)
    int32_t framesize;          // co_framesize / co_nlocalsplus cached for frame push (docs/56)
    int32_t nlocalsplus;
    uint64_t counter;
    int status;                 // CodeStatus (int-typed for atomic accessors)
    int32_t exact_args;         // co_argcount when plain exact positional args, else -1 (docs/69)
    int32_t direct_args;        // total pos+kwonly args when (CO_VARARGS|CO_VARKEYWORDS|CO_OPTIMIZED)==CO_OPTIMIZED, else -1
    PyObject *failure_reason;
    void *entry;
    void *direct;               // code's direct entry (docs/80), or nullptr
    void *frameless;            // code's frameless register-passing entry, or nullptr
    UnboxedTarget *unboxed_target;      // code's typed unboxed-int frameless target, or nullptr
    void *fast_direct_entry;    // == entry iff READY && direct != nullptr && tier_up_at == 0 && live session, else nullptr
    void *fast_gen_entry;       // == entry iff READY && tier_up_at == 0 && live session, else nullptr
    void *fast_frameless_entry; // == frameless iff READY && frameless != nullptr && tier_up_at == 0 && live session (sync-await for coros)
    UnboxedTarget *fast_unboxed_target; // == unboxed_target iff READY && unboxed_target != nullptr && tier_up_at == 0 && live session
    CodeState *fast_prev;
    CodeState *fast_next;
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
    PyObject *hookless_func_wref;         // weakref to func captured at COUNTING->QUEUED in hookless mode (rt_lock)
    UnboxedTarget *owned_unboxed_target;  // owned allocation for current compile (reclaimed on retire/free)
    CodeState *live_prev;                 // intrusive live active-code list (Stage 3 budget & eviction)
    CodeState *live_next;
    int live_linked;
    size_t active_code_bytes;
    size_t active_deopt_bytes;
    Py_ssize_t retired_count;             // monotonic count of retired versions (observability)
    uint64_t last_used_ns;
    uint8_t cold_probe_state;             // 0 = normal, 1 = armed (fast_* cleared), 2 = touched (second chance)
    uint8_t had_frameless;                // 1 if current compile ever published a frameless or unboxed entry
    uint8_t had_unboxed;                  // 1 if current compile ever published an unboxed entry
    uint8_t active_pool;                  // CodePool of active code_mem
    uint32_t deopt_site_off[DEOPT_SITES];
    uint32_t deopt_site_n[DEOPT_SITES];
    void *saved_entry;          // detached entry preserved across storm/dep recompile until attach or noop restore
    void *saved_direct;
    void *saved_frameless;
    UnboxedTarget *saved_unboxed_target;
    uint64_t *active_dep_valid; // &DepBlock::valid for the active compile (kept alive by metadata/retired_metadata)
    uint64_t deopts_at_attach;  // deopts snapshot when active entry was attached (for delta storm & queue priority)
    uint64_t detached_calls;    // calls observed while temporarily detached awaiting recompile (for queue priority)
    int64_t deopt_window_start_ns;  // monotonic ns at start of active rate-aware storm window (0 = unset)
    uint64_t deopt_window_base;     // deopts count at start of active rate-aware storm window
    int64_t last_storm_ns;          // monotonic ns of last storm trigger (resets storm_recompiles after cooldown)
    uint32_t storm_recompiles;      // consecutive storm-triggered recompiles within cooldown (drives backoff)
    uint32_t detached_for_storm;    // non-zero if current detachment was triggered by a storm (not DepSet invalidation)
    uint8_t self_code;              // 0 = unchecked, 1 = self-accel eligible compiler code, 2 = ineligible
    uint8_t hookless_self_queued;   // 0 = not in self_swap_pending, 1 = queued for next swap_vectorcalls batch
};


struct RtState {
    int installed;
    PyInterpreterState *interp;
    _PyFrameEvalFunction previous_eval_frame;
    uint64_t generation;
    uint64_t reuse_from;        // first session of the engine now installed (fresh resets it)
    CodeQueue compile_queue;
    CodeQueue tier_up_queue;
    CodeQueue self_compile_queue;
    CodeQueue self_tier_up_queue;
    int tier_up_streak;
    int self_tier_up_streak;
    int self_user_streak;
    uint64_t threshold;
    uint64_t effective_threshold;  // dynamic queue-backpressure threshold (== threshold while compile_queue <= 64)
    uint64_t self_threshold;       // call threshold for self-accel compiler code
    uint64_t self_max_bytecode;    // max co_code byte length for live self-compile (0 = unlimited)
    int self_interleave;           // 0 = strict user-first; K > 0 = serve 1 self compile after K user compiles
    void *self_prefixes;           // std::vector<std::string>* of eligible filename prefixes (owned, guarded by rt lock)
    int64_t storm_window_ns;       // max ns window for DEOPT_STORM deopts to count as a storm (default 5s)
    int call_stats;
    PyTypeObject *code_memory_type;
    PyTypeObject *raw_words_type;
    PyTypeObject *profile_store_type;
    // Hookless vectorcall mode (docs/74)
    int hookless;
    PyObject *monitoring_disable;
    PyMutex swap_mutex;
    PyObject *swap_pending;
    void *self_swap_pending;        // std::vector<PyObject *>* of self-accel funcs awaiting vectorcall swap (swap_mutex)
    // Synchronous single-thread debug mode (invoked on the calling thread instead of background workers)
    PyObject *sync_callback;
    int sync_pending;
    int monitoring_override;        // non-zero when DebugConfig allows compile/run under monitoring
    RtState *next_active;
};


RtState *
get_state(PyObject *module);

// LOAD_ATTR sites taking the generic path, counted per (code, byte offset) while diagnostics ask for it (docs/50).
extern int diag_attr_misses;
extern uint64_t own_monitors;
void count_attr_miss(PyCodeObject *code, Py_ssize_t offset);


// === Direct frame evaluation, calls & generator resume ===


// Run a frame a jitted caller just pushed for a direct call: its native code when the eval-frame hook would run it,
// else _PyEval_EvalFrame (docs/45). Returns the result (new reference) or NULL with an exception set.
PyObject *
eval_pushed_frame(PyThreadState *tstate, _PyInterpreterFrame *frame);

// The same for a frame whose code state the caller's plan pinned (docs/54): no code-state lookup.
PyObject *
eval_pushed_frame_known(PyThreadState *tstate, _PyInterpreterFrame *frame, CodeState *code_state);

// Direct-entry CALL / CALL_KW / unpacked *args vector / CALL_FUNCTION_EX from native code (docs/69).
PyObject *
call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
call_vec(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *vec, int nargs);

PyObject *
call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);

PyObject *
call_map_ctor(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *args_buf);

// Direct in-place generator/coroutine creation for a READY, unmonitored generator whose first opcode is
// RETURN_GENERATOR (skips temporary thread-frame push/copy/pop). Returns nullptr (no error, args untouched) on miss.
PyObject *
make_gen_direct_window(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyStackRef *window,
    _PyStackRef *args,
    int total_args,
    PyObject *defaults,
    Py_ssize_t missing,
    CodeState *code_state
);

PyObject *
make_gen_direct_borrowed(
    PyThreadState *tstate,
    PyObject *func,
    PyObject *self,
    PyObject *const *items,
    int nargs,
    PyObject *defaults,
    Py_ssize_t missing,
    CodeState *code_state
);

// A suspended generator/coroutine whose code is compiled, resumed directly (docs/72).
inline constexpr int GEN_NOT_TAKEN = -2;
int
gen_resume(PyThreadState *tstate, PyGenObject *gen, PyObject *arg, PyObject **out);


// === HIR spliced-callee frame management (shared with deopt_vm.cc and calls.cc) ===


void
hir_note_resume(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    CodeState *callee_state,
    uint32_t callee_offset
);

_PyInterpreterFrame *
hir_push_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *prev,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape
);

int
hir_leave_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    uintptr_t entry_breaker,
    int flags
);

void
hir_own_pushed(
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee
);

PyObject *
hir_finish_pushed(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    PyObject *result,
    int pops,
    const int64_t *next_offsets,
    int flags
);

void
hir_frameless_push_deopt(
    PyThreadState *tstate,
    PyObject *func,
    _PyStackRef *vals,
    uint64_t shape,
    int64_t next_offset,
    _PyStackRef pending_drop
);

PyObject *
hir_frameless_finish(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller
);


// === Monitoring, bytecode & inline frame-push helpers ===


bool
code_monitored(PyInterpreterState *interp, PyCodeObject *code);

int
frame_wants_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame);


// A frame's bytecode (docs/56): index 0 is co_code_adaptive directly without loading the TLBC table.
inline _Py_CODEUNIT *
frame_bytecode(_PyInterpreterFrame *frame, PyCodeObject *code)
{
    if (frame->tlbc_index == 0) {
        return _PyCode_CODE(code);
    }
    return reinterpret_cast<_Py_CODEUNIT *>(_PyCode_GetTLBCArray(code)->entries[frame->tlbc_index]);
}


// Whether a function is called by pushing its frame: default _PyFunction_Vectorcall or our hookless entry (docs/72, 74).
extern vectorcallfunc default_function_vectorcall;

PyObject *
vectorcall_entry(PyObject *func, PyObject *const *args, size_t nargsf, PyObject *kwnames);

inline bool
function_is_plain(PyObject *func)
{
    vectorcallfunc vc = reinterpret_cast<PyFunctionObject *>(func)->vectorcall;
    return vc == default_function_vectorcall || vc == vectorcall_entry;
}


// _PyFrame_PushUnchecked and _PyFrame_Initialize, transcribed (pycore_interpframe.h, 3.15.3; docs/56).
inline _PyInterpreterFrame *
frame_push(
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


}  // namespace rt
