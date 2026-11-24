#pragma once

#include "python.hh"

// Everything declared here is the extension's own (docs/56): hidden, so a call from one translation unit to another
// is a direct call, not one through the PLT - these are on the path of every Python call the generated code makes.
#pragma GCC visibility push(hidden)


#define PAAL_DEOPT_SITES 8

typedef enum {
    PAAL_CODE_COUNTING = 0,
    PAAL_CODE_QUEUED = 1,
    PAAL_CODE_DISABLED = 2,
    PAAL_CODE_FAILED = 3,
    PAAL_CODE_READY = 4,
} PaalCodeStatus;


// The eval-frame hook reads a code's state without taking the runtime lock (docs/38): `status` and `entry` are read
// with acquire loads and published with release stores; `counter`, `native_calls`, `tier_up_at` and `generation` are
// accessed with relaxed atomics (the two counters are approximate under contention - only tier-up policy reads them);
// the COUNTING -> QUEUED and tier-up transitions are claimed by compare-exchange, so exactly one caller enqueues. Every
// other field, and every multi-field update, is still made under the runtime lock.
// Where a compile request came from (docs/63): the frame the hook made it for. The compiler wants the dicts a code
// object's functions run in - each LOAD_GLOBAL's form, the pair the optimized code is entered for, the dicts an inlined
// body reads its globals in - and a code object does not say: it found a function by asking the collector for the
// code's referrers, a walk of the whole heap with the world stopped, per compile. The frame in the hook's hand has
// them. A request holds nothing of its frame's alive - it may wait a long time, and a namespace dropped meanwhile
// must go when it is dropped - only the means to find the dicts again if they are still there: a weak reference to
// the frame's function; and, for when that is gone (a closure made per call), the two dicts' addresses, which the
// compile thread looks for among the modules' namespaces. All null for a request made from outside the hook.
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


typedef struct {
    PyCodeObject *code;        // borrowed (this state hangs off the code's co_extra slot, freed with it)
    // the code's co_framesize and co_nlocalsplus (docs/56): fixed for its life, kept here so that pushing a frame for
    // a call whose state the plan pinned reads this struct - already in hand - and not the code object
    int32_t framesize;
    int32_t nlocalsplus;
    uint64_t counter;
    int status;                // a PaalCodeStatus (int-typed for the atomic accessors)
    // the code's co_argcount when a call of exactly that many positional arguments needs nothing bound - no *args,
    // **kwargs or keyword-only parameters (CPython's CALL_PY_EXACT_ARGS shape) - else -1: fixed for its life (docs/69)
    int32_t exact_args;
    // total positional + kwonly parameters when (CO_VARARGS|CO_VARKEYWORDS|CO_OPTIMIZED) == CO_OPTIMIZED, else -1:
    // checked by CALL_BOUND after compile-time argument binding (CALL_FOUND continues checking exact_args)
    int32_t direct_args;
    PyObject *failure_reason;
    void *entry;
    // The code's direct entry (docs/80), or nullptr: generated code of this code's own that a compiled caller calls
    // with the call's window - it makes the frame itself, runs `entry` on it and takes the frame down. Set by the
    // engine once the code is attached (set_direct_entry), cleared when other code is attached. It asks for itself
    // what it needs to know of this state (READY, no tier-up being counted), so nothing else here has to keep it
    // in step. Read with a plain load by generated code.
    void *direct;
    PyObject *code_mem;
    PyObject *metadata;
    uint64_t native_calls;
    uint64_t deopts;           // native runs that handed their frame to the interpreter (observability; relaxed)
    uint64_t generation;       // the install session this state belongs to; a stale generation is reset on next access
    uint64_t tier_up_at;       // if nonzero, re-queue for a specialized recompile once native_calls reaches this
    int tier_up_queued;        // a tier-up request waits in the queue: another made meanwhile is served by it (docs/50)
    int run_under_monitoring;  // run the native code even while monitoring is active (@compile_under_instrumentation)
    PyObject *retired_code_mem; // the pre-tier-up CodeMemory, retained (not freed) so a concurrent call can't run freed code
    PyObject *retired_metadata; // the pre-tier-up metadata, retained so the retired code's baked feedback buffer stays live
    // the bytecode offsets this code's native runs deopted at, with counts (docs/53): the first PAAL_DEOPT_SITES
    // distinct sites, UINT32_MAX an empty slot; relaxed, advisory - the runtime despecializes a storming site
    uint32_t deopt_site_off[PAAL_DEOPT_SITES];
    uint32_t deopt_site_n[PAAL_DEOPT_SITES];
} PaalCodeState;


typedef struct PaalRtState {
    int installed;

    PyInterpreterState *interp;

    _PyFrameEvalFunction previous_eval_frame;

    // Per-code state lives in each code object's co_extra slot (O(1) lookup, freed with the code - no leak), keyed off
    // this session's generation so a re-install re-compiles rather than reusing a prior session's state.
    uint64_t generation;
    // the first session of the engine now installed (paal.engines): what an earlier session compiled - or failed to -
    // was another engine's, and is not this one's to reuse
    uint64_t reuse_from;

    PaalCodeQueue compile_queue;  // first compiles, in the order the functions crossed the threshold
    PaalCodeQueue tier_up_queue;  // functions already at baseline that ran hot: served first (docs/49)
    int tier_up_streak;           // tier-ups taken in a row while first compiles waited: bounded (docs/50)

    uint64_t threshold;

    // count every native call in PaalCodeState.native_calls (an observability stat - tests use it to prove code ran
    // native). Off by default: a per-call store to a shared code state bounces its cache line between threads. Calls
    // are always counted while a tier-up is armed, which is what the counter is for.
    int call_stats;

    PyTypeObject *code_memory_type;

    // Installed with no eval-frame hook (docs/74): frames reach compiled code through their function's vectorcall
    // (paal_vectorcall_entry), and the interpreter's own frames are counted by sys.monitoring's PY_START.
    int hookless;
    PyObject *monitoring_disable;  // sys.monitoring.DISABLE: what the PY_START callback answers for a code given up on
    PyMutex swap_mutex;
    PyObject *swap_pending;        // a set of weak references: functions the interpreter still runs, their code compiled

    PaalRtState *next_active;
} PaalRtState;


// LOAD_ATTR sites taking the generic path, counted per (code, byte offset) while diagnostics ask for it (docs/50)
extern int paal_rt_diag_attr_misses;
void paal_rt_count_attr_miss(PyCodeObject *code, Py_ssize_t offset);

PaalRtState *
paal_rt_get_state(PyObject *module);

// _PyDict_GetKeysVersionForCurrentState, transcribed (docs/42): the dict's keys version, assigned if it had none, and
// the dict marked shared. Call under the dict's critical section; 0 when the version space is exhausted.
uint32_t
paal_rt_dict_keys_version(PyInterpreterState *interp, PyDictObject *dict);

// Run a frame a jitted caller just pushed for a direct call: its native code when the eval-frame hook would run it,
// else _PyEval_EvalFrame (docs/45). Returns the result (new reference) or NULL with an exception set.
PyObject *
paal_rt_eval_pushed_frame(PyThreadState *tstate, _PyInterpreterFrame *frame);

// A suspended generator - or a coroutine - whose code is compiled, resumed without the type's tp_iternext or am_send,
// gen_send_ex2 and the hook (docs/72). `arg` is borrowed: the value sent, or nullptr for __next__. 0: it yielded
// *out; 1: it returned *out; -1: it raised; PAAL_GEN_NOT_TAKEN: nothing was touched, and the general way answers.
#define PAAL_GEN_NOT_TAKEN (-2)
int
paal_rt_gen_resume(PyThreadState *tstate, PyGenObject *gen, PyObject *arg, PyObject **out);

// CALL from native code: the window [callable, self_or_null, args...] called and consumed, as paal_call_py does it -
// which this is, with its commonest case (a plain function's exact call into native code) made in one piece (docs/69).
PyObject *
paal_rt_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

// CALL_FUNCTION_EX with unpacked virtual *args in a C-stack buffer [callable, NULL, arg0..arg{n-1}], consumed.
PyObject *
paal_rt_call_vec(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *vec, int nargs);

// CALL_FUNCTION_EX on frame window [func, null, callargs, kwargs_or_null] (lent), fast-pathing direct native entry.
PyObject *
paal_rt_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);

PyObject *
paal_helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);


// hir's direct entries (docs/80), the two things one leaves to the runtime: a frame whose code returned the deopt
// sentinel handed to the interpreter (which owns it from there), and a returned frame's teardown.
PyObject *
paal_hir_direct_deopt(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *code_state);
void
paal_hir_direct_leave(PyThreadState *tstate, _PyInterpreterFrame *frame);
PyObject *paal_hir_gen_ended(
    PyThreadState *tstate, PyGenObject *gen, PaalCodeState *code_state, PyObject *result);
int paal_hir_send_ended(
    PyThreadState *tstate, PyGenObject *gen, PaalCodeState *code_state, PyObject *result, PyObject **out);


// hir: a spliced call's body that cannot go on - counted, and finished by the interpreter from the frame it never
// had; and lazy frame push/pop/finish around un-inlined call-outs inside spliced bodies (rt.cc)
void
paal_hir_note_resume(PyThreadState *tstate, _PyInterpreterFrame *caller);
PyObject *
paal_hir_finish_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape);
_PyInterpreterFrame *
paal_hir_push_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *prev,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape);
int
paal_hir_leave_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    uintptr_t entry_breaker,
    int flags);
void
paal_hir_own_pushed(
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee);
PyObject *
paal_hir_finish_pushed(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    PyObject *result,
    int pops,
    const int64_t *next_offsets,
    int flags);

// The same for a frame whose code state the caller's plan pinned (docs/54): no code-state lookup, no dispatch - the
// generation, status, monitoring and entry checks the hook would make, then the native code (counting toward the
// callee's tier-up as the hook does), else _PyEval_EvalFrame.
PyObject *
paal_rt_eval_pushed_frame_known(PyThreadState *tstate, _PyInterpreterFrame *frame, PaalCodeState *code_state);

// Does monitoring want this code's events (globally, or local events on the code)? (docs/41, docs/45)
bool
paal_rt_code_monitored(PyInterpreterState *interp, PyCodeObject *code);

// Should this running jitted frame continue in the interpreter, because monitoring now wants its events (global or
// local to its code) and its code did not opt in to running native under monitoring? (docs/41)
int
paal_rt_frame_wants_interpreter(PyThreadState *tstate, _PyInterpreterFrame *frame);


// A frame's bytecode (docs/56): _PyFrame_GetBytecode. A code object's thread-local bytecode table holds the code's
// own bytecode at index 0 (codeobject.c: entries[0] = co_code_adaptive - the main thread's index), so a frame at
// that index needs no load of the table at all; any other index reads it as CPython does.
static inline _Py_CODEUNIT *
paal_frame_bytecode(_PyInterpreterFrame *frame, PyCodeObject *code)
{
    if (frame->tlbc_index == 0) {
        return _PyCode_CODE(code);
    }
    return reinterpret_cast<_Py_CODEUNIT *>(_PyCode_GetTLBCArray(code)->entries[frame->tlbc_index]);
}


// Whether a function is called by pushing its frame: its vectorcall is the one every function is made with
// (_PyFunction_Vectorcall, which libpython does not export: read off a function at start-up). One whose vectorcall
// was replaced (PyFunction_SetVectorcall) must be called through it - ceval's own frame pushes are all behind this
// test, or behind a function version that the replacement clears (docs/72, 74).
extern vectorcallfunc paal_default_function_vectorcall;

// The entry a function is given in place of the default where no eval-frame hook is installed (docs/74).
PyObject *
paal_vectorcall_entry(PyObject *func, PyObject *const *args, size_t nargsf, PyObject *kwnames);

static inline bool
paal_function_is_plain(PyObject *func)
{
    vectorcallfunc vc = reinterpret_cast<PyFunctionObject *>(func)->vectorcall;
    // (the entry paal gives a function where no hook is installed pushes the frame its code asks for, as these do)
    return vc == paal_default_function_vectorcall || vc == paal_vectorcall_entry;
}


// _PyFrame_PushUnchecked and _PyFrame_Initialize, transcribed (pycore_interpframe.h, 3.14.10; docs/56) - must be
// guarded by _PyThreadState_HasStackSpace, consumes the reference to `func` - with two differences that change
// nothing a frame can be asked: the sizes come from the caller (the code's, or a pinned code state's copy of them),
// and a thread at bytecode index 0 starts the frame on the code's own bytecode without loading the thread-local
// table to find that out (_PyFrame_InitializeTLBC's answer for index 0, see paal_frame_bytecode). The table was a
// cache miss of its own on every call: one allocation per code object, read for one pointer.
static inline _PyInterpreterFrame *
paal_frame_push(
    PyThreadState *tstate,
    _PyStackRef func,
    PyCodeObject *code,
    int framesize,
    int nlocalsplus,
    int null_locals_from,
    _PyInterpreterFrame *previous)
{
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
    for (int i = null_locals_from; i < nlocalsplus; i++) {
        frame->localsplus[i] = PyStackRef_NULL;
    }
    return frame;
}


#pragma GCC visibility pop
