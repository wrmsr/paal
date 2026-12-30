// `paal._rt` CPython extension module entry point: session install/uninstall, code-state & compile-queue Python API,
// diagnostics, method-table collection, and module lifecycle slots.
//
// The runtime implementation is organized across sibling translation units in `paal/_rt/` (all compiled into this
// single extension with hidden internal visibility, inside `namespace rt`):
//   - registry.hh:       footer-macro auto-registration for module methods (RT_METHOD) and native helpers (RT_HELPER)
//   - codestate.{hh,cc}: co_extra per-code state, runtime lock, fast-entry list, compile/tier-up queues
//   - eval.{hh,cc}:      eval-frame hook, hookless vectorcall & PY_START, monitoring checks, deopt handoff
//   - calls.{hh,cc}:     direct native call dispatch, __call__ probe, fused map ctor, direct gen creation/resume
//   - hir_frames.cc:     HIR spliced-callee lazy frame push/leave/finish, frameless deopt stack, gen/send endings
//   - virtpool.{hh,cc}:  per-thread scratch pool for short-lived virtual dicts and tuples
//   - layout.cc:         offsetof/sizeof CPython ABI layout tables, build info, bytecode & code snapshots
//   - plans.{hh,cc}:     compile-time attr/method/slot/getset/store/ctor fast-path planners
//   - watches.{hh,cc}:   dict/type/function watchers, dependency blocks, ABC/SGA caches
//   - noted_types.{hh,cc}: weak-referenced noted-type feedback registry
//   - helpers.{hh,cc}:   runtime helper address table & general call/bind fallbacks
//   - codememory.{hh,cc}: 2 MB huge-page-aligned executable code arena & CodeMemory type

#include "python.hh"

#include <stdint.h>
#include <unistd.h>

#include <algorithm>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

#include "calls.hh"
#include "codememory.hh"
#include "codestate.hh"
#include "eval.hh"
#include "noted_types.hh"
#include "plans.hh"
#include "raii.hh"
#include "reclaim.hh"
#include "registry.hh"
#include "rt.hh"
#include "words.hh"

#include "internal/pycore_ceval.h"          // _PyEval_EvalFrameDefault
#include "internal/pycore_freelist_state.h" // _Py_freelists
#include "internal/pycore_pystate.h"        // _PyThreadStateImpl
#include "internal/pycore_qsbr.h"           // _qsbr_thread_state, _qsbr_shared


namespace rt {


RtState *
get_state(PyObject *module)
{
    RtState *state = static_cast<RtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        PyErr_SetString(PyExc_RuntimeError, "paal._rt module state is unavailable");
        return nullptr;
    }
    return state;
}


// === Session install / uninstall / mode ===


static PyObject *
py_install(PyObject *module, PyObject *args, PyObject *kwargs)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    static char *kwlist[] = {
        const_cast<char *>("threshold"),
        const_cast<char *>("call_stats"),
        const_cast<char *>("fresh"),
        const_cast<char *>("hookless"),
        const_cast<char *>("monitoring_disable"),
        const_cast<char *>("storm_window_ns"),
        const_cast<char *>("self_threshold"),
        const_cast<char *>("self_prefixes"),
        const_cast<char *>("self_interleave"),
        const_cast<char *>("self_max_bytecode"),
        const_cast<char *>("max_code_bytes"),
        const_cast<char *>("high_watermark_bytes"),
        const_cast<char *>("low_watermark_bytes"),
        const_cast<char *>("evict_idle_ns"),
        const_cast<char *>("sync_callback"),
        const_cast<char *>("monitoring_override"),
        nullptr,
    };
    unsigned long long threshold = 10;
    int call_stats = 0;
    int fresh = 0;
    int hookless = 0;
    PyObject *monitoring_disable = nullptr;
    long long storm_window_ns = DEOPT_WINDOW_DEFAULT_NS;
    unsigned long long self_threshold = 200;
    PyObject *self_prefixes_obj = nullptr;
    int self_interleave = 0;
    unsigned long long self_max_bytecode = 4096;
    unsigned long long max_code_bytes = 0;
    unsigned long long high_watermark_bytes = 0;
    unsigned long long low_watermark_bytes = 0;
    unsigned long long evict_idle_ns = 0;
    PyObject *sync_callback = nullptr;
    int monitoring_override = 0;
    if (!PyArg_ParseTupleAndKeywords(
        args,
        kwargs,
        "|KpppOLKOiKKKKKOp:install",
        kwlist,
        &threshold,
        &call_stats,
        &fresh,
        &hookless,
        &monitoring_disable,
        &storm_window_ns,
        &self_threshold,
        &self_prefixes_obj,
        &self_interleave,
        &self_max_bytecode,
        &max_code_bytes,
        &high_watermark_bytes,
        &low_watermark_bytes,
        &evict_idle_ns,
        &sync_callback,
        &monitoring_override
    )) {
        return nullptr;
    }
    if (sync_callback == Py_None) {
        sync_callback = nullptr;
    }
    if (sync_callback != nullptr && !PyCallable_Check(sync_callback)) {
        PyErr_SetString(PyExc_TypeError, "sync_callback must be callable or None");
        return nullptr;
    }
    if (threshold == 0) {
        threshold = 1;
    }
    if (self_threshold == 0) {
        self_threshold = 1;
    }
    if (self_interleave < 0) {
        self_interleave = 0;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);

    if (_Py_atomic_load_int_acquire(&state->installed)) {
        if (
            _Py_atomic_load_ptr_relaxed(&state->interp) != interp ||
            (!_Py_atomic_load_int_relaxed(&state->hookless) && current != eval_frame)
        ) {
            PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook state is inconsistent");
            return nullptr;
        }
        Py_RETURN_NONE;
    }

    if (!hookless && current != nullptr && current != _PyEval_EvalFrameDefault) {
        PyErr_SetString(PyExc_RuntimeError, "another eval-frame hook is already installed");
        return nullptr;
    }
    PyRef pending;
    if (hookless) {
        pending = PyRef::steal(PySet_New(nullptr));
        if (!pending) {
            return nullptr;
        }
    }

    if (ensure_extra_index() < 0) {
        return nullptr;
    }

    void *parsed_self_prefixes = nullptr;
    if (parse_self_prefixes(self_prefixes_obj, &parsed_self_prefixes) < 0) {
        return nullptr;
    }

    void *self_pending = nullptr;
    if (hookless) {
        self_pending = alloc_self_swap_pending();
        if (self_pending == nullptr) {
            free_self_prefixes(parsed_self_prefixes);
            return nullptr;
        }
    }

    state->previous_eval_frame = current;
    Py_XSETREF(state->monitoring_disable, hookless ? Py_XNewRef(monitoring_disable) : nullptr);
    PyObject *old_swap_pending = nullptr;
    void *old_self_swap_pending = nullptr;
    {
        PyMutexGuard guard(&state->swap_mutex);
        old_swap_pending = state->swap_pending;
        state->swap_pending = pending.release();
        old_self_swap_pending = state->self_swap_pending;
        state->self_swap_pending = self_pending;
    }
    Py_XDECREF(old_swap_pending);
    free_self_swap_pending(old_self_swap_pending);
    _Py_atomic_store_uintptr_release(&clean_ivers, UINTPTR_MAX);
    _Py_atomic_store_uintptr_release(&monitored_ivers, UINTPTR_MAX);
    _Py_atomic_store_uint64_relaxed(&own_monitors, hookless ? OWN_MONITORS : 0);

    uint64_t gen;
    void *old_self_prefixes = nullptr;
    PyObject *old_sync_cb = nullptr;
    {
        RuntimeLockGuard guard;
        _Py_atomic_store_ptr_relaxed(&state->interp, interp);
        state->threshold = static_cast<uint64_t>(threshold);
        _Py_atomic_store_uint64_relaxed(&state->effective_threshold, state->threshold);
        _Py_atomic_store_uint64_relaxed(&state->self_threshold, static_cast<uint64_t>(self_threshold));
        _Py_atomic_store_uint64_relaxed(&state->self_max_bytecode, static_cast<uint64_t>(self_max_bytecode));
        state->self_interleave = self_interleave;
        state->self_tier_up_streak = 0;
        state->self_user_streak = 0;
        old_self_prefixes = swap_self_prefixes_locked(state, parsed_self_prefixes);
        old_sync_cb = state->sync_callback;
        state->sync_callback = Py_XNewRef(sync_callback);
        _Py_atomic_store_int_release(&state->sync_pending, 0);
        _Py_atomic_store_int_release(&sync_mode, sync_callback != nullptr ? 1 : 0);
        _Py_atomic_store_int_relaxed(&state->monitoring_override, monitoring_override != 0 ? 1 : 0);
        _Py_atomic_store_int64_relaxed(&state->storm_window_ns, static_cast<int64_t>(storm_window_ns));
        _Py_atomic_store_int_relaxed(&state->call_stats, call_stats);
        _Py_atomic_store_int_relaxed(&state->hookless, hookless);
        gen = ++generation_counter;  // a fresh session: prior states are stale and re-count
        _Py_atomic_store_uint64_relaxed(&state->generation, gen);
        if (fresh) {
            state->reuse_from = gen;  // ... and what they compiled is another engine's
        }
        _Py_atomic_store_int_release(&state->installed, 1);
        state->next_active = active_states;
        _Py_atomic_store_ptr_release(&active_states, state);
    }
    Py_XDECREF(old_sync_cb);
    free_self_prefixes(old_self_prefixes);
    budget_configure(
        static_cast<uint64_t>(max_code_bytes),
        static_cast<uint64_t>(high_watermark_bytes),
        static_cast<uint64_t>(low_watermark_bytes),
        static_cast<uint64_t>(evict_idle_ns)
    );

    // publish for the hook's lock-free path (after every field above is set)
    // (the word generated code compares a code state's generation with before entering its code directly: no
    // generation's in a session that counts every call - a direct entry counts none)
    _Py_atomic_store_uint64_release(&live_generation, call_stats ? 0 : gen);
    _Py_atomic_store_ptr_release(&hot_state, state);
    (void)global_monitors_clean(_PyThreadState_GET());

    if (!hookless) {
        _PyInterpreterState_SetEvalFrameFunc(interp, eval_frame);
    }

    Py_RETURN_NONE;
}
RT_METHOD(
    install,
    py_install,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Install the paal eval-frame hook (or hookless vectorcall session).")
);


static void
uninstall_state_cleanup(RtState *state, PyInterpreterState *interp, bool is_teardown)
{
    bool was_installed = (_Py_atomic_load_int_acquire(&state->installed) != 0);
    int was_hookless = _Py_atomic_load_int_relaxed(&state->hookless);

    if (was_installed) {
        if (_Py_atomic_load_ptr_acquire(&hot_state) == state) {
            _Py_atomic_store_uint64_release(&live_generation, 0);
            _Py_atomic_store_uintptr_release(&clean_ivers, UINTPTR_MAX);
            _Py_atomic_store_uintptr_release(&monitored_ivers, UINTPTR_MAX);
            _Py_atomic_store_ptr_release(&hot_state, nullptr);
        }

        if (!was_hookless) {
            if (interp != nullptr && (!is_teardown || _PyInterpreterState_GetEvalFrameFunc(interp) == eval_frame)) {
                _PyInterpreterState_SetEvalFrameFunc(
                    interp,
                    state->previous_eval_frame != nullptr ? state->previous_eval_frame : _PyEval_EvalFrameDefault
                );
            }
        }
        else {
            // (the functions given the entry keep it: with no session installed it runs them in the interpreter)
            _Py_atomic_store_uint64_relaxed(&own_monitors, 0);
            _Py_atomic_store_int_relaxed(&state->hookless, 0);
        }
    }

    if (was_hookless || is_teardown) {
        PyObject *old_swap_pending = nullptr;
        void *old_self_swap_pending = nullptr;
        {
            PyMutexGuard guard(&state->swap_mutex);
            old_swap_pending = state->swap_pending;
            state->swap_pending = nullptr;
            old_self_swap_pending = state->self_swap_pending;
            state->self_swap_pending = nullptr;
        }
        Py_XDECREF(old_swap_pending);
        free_self_swap_pending(old_self_swap_pending);
        Py_CLEAR(state->monitoring_disable);
    }

    CodeQueue detached[4];
    void *old_self_prefixes = nullptr;
    PyObject *old_sync_cb = nullptr;
    {
        RuntimeLockGuard guard;
        if (was_installed) {
            _Py_atomic_store_int_release(&state->installed, 0);
            _Py_atomic_store_int_relaxed(&state->monitoring_override, 0);
            _Py_atomic_store_ptr_relaxed(&state->interp, nullptr);
            fast_list_clear_all();
            RtState **link = &active_states;
            while (*link != nullptr) {
                if (*link == state) {
                    RtState *next = (*link)->next_active;
                    if (link == &active_states) {
                        _Py_atomic_store_ptr_release(&active_states, next);
                    }
                    else {
                        *link = next;
                    }
                    break;
                }
                link = &(*link)->next_active;
            }
            state->next_active = nullptr;
        }
        old_self_prefixes = swap_self_prefixes_locked(state, nullptr);
        old_sync_cb = state->sync_callback;
        state->sync_callback = nullptr;
        _Py_atomic_store_int_release(&state->sync_pending, 0);
        _Py_atomic_store_int_release(&sync_mode, 0);
        detach_compile_queues(state, detached);
        // States (including any left QUEUED with the now-released queue) are no longer enumerable - they live on their
        // code objects' co_extra. A future re-install bumps the generation, so each resets to COUNTING on next access.
    }
    Py_XDECREF(old_sync_cb);
    free_self_prefixes(old_self_prefixes);
    release_detached_queues(detached);
    if (was_installed) {
        budget_configure(0, 0, 0, 0);
        noted_types_settle();  // (docs/63: no compile thread is left to; the registry must not keep a type)
        state->previous_eval_frame = nullptr;
    }
}


static PyObject *
py_uninstall(PyObject *module, PyObject *Py_UNUSED(args))
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!_Py_atomic_load_int_acquire(&state->installed)) {
        Py_RETURN_NONE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);
    int was_hookless = _Py_atomic_load_int_relaxed(&state->hookless);

    if (_Py_atomic_load_ptr_relaxed(&state->interp) != interp || (!was_hookless && current != eval_frame)) {
        PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook is not currently installed");
        return nullptr;
    }

    uninstall_state_cleanup(state, interp, false);

    Py_RETURN_NONE;
}
RT_METHOD(
    uninstall,
    py_uninstall,
    METH_NOARGS,
    PyDoc_STR("Uninstall the paal eval-frame hook.")
);


static PyObject *
py_is_installed(PyObject *module, PyObject *Py_UNUSED(args))
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!_Py_atomic_load_int_acquire(&state->installed)) {
        Py_RETURN_FALSE;
    }
    PyInterpreterState *interp = PyInterpreterState_Get();
    if (_Py_atomic_load_ptr_relaxed(&state->interp) != interp) {
        Py_RETURN_FALSE;
    }
    if (
        _Py_atomic_load_int_relaxed(&state->hookless) ||
        _PyInterpreterState_GetEvalFrameFunc(interp) == eval_frame
    ) {
        Py_RETURN_TRUE;
    }
    Py_RETURN_FALSE;
}
RT_METHOD(
    is_installed,
    py_is_installed,
    METH_NOARGS,
    PyDoc_STR("Return whether paal is installed.")
);


// How frames reach compiled code in the installed session (docs/74): 'hook' (the eval-frame hook), 'vectorcall' (no
// hook: each function's own entry), or None with nothing installed.
static PyObject *
py_entry_mode(PyObject *module, PyObject *Py_UNUSED(args))
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!_Py_atomic_load_int_acquire(&state->installed)) {
        Py_RETURN_NONE;
    }
    PyInterpreterState *interp = static_cast<PyInterpreterState *>(_Py_atomic_load_ptr_relaxed(&state->interp));
    if (interp != nullptr && _PyInterpreterState_GetEvalFrameFunc(interp) == eval_frame) {
        return PyUnicode_FromString("hook");
    }
    return PyUnicode_FromString(_Py_atomic_load_int_relaxed(&state->hookless) ? "vectorcall" : "none");
}
RT_METHOD(
    entry_mode,
    py_entry_mode,
    METH_NOARGS,
    PyDoc_STR("How frames reach compiled code: 'hook', 'vectorcall', or None when nothing is installed.")
);


static PyObject *
py_has_vectorcall_entry(PyObject *Py_UNUSED(module), PyObject *func)
{
    if (!PyFunction_Check(func)) {
        PyErr_SetString(PyExc_TypeError, "expected a function");
        return nullptr;
    }
    void *vc = _Py_atomic_load_ptr_relaxed(&reinterpret_cast<PyFunctionObject *>(func)->vectorcall);
    return PyBool_FromLong(vc == reinterpret_cast<void *>(vectorcall_entry));
}
RT_METHOD(
    has_vectorcall_entry,
    py_has_vectorcall_entry,
    METH_O,
    PyDoc_STR("Whether a function has been given paal's vectorcall entry.")
);


static PyObject *
py_note_monitoring_mark(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    _Py_atomic_store_int_release(&any_monitoring_mark, 1);
    Py_RETURN_NONE;
}
RT_METHOD(
    note_monitoring_mark,
    py_note_monitoring_mark,
    METH_NOARGS,
    PyDoc_STR("Record that a code object opted into compile/run under active sys.monitoring.")
);


static PyObject *
py_set_thread_disabled(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    int disabled = PyObject_IsTrue(arg);
    if (disabled < 0) {
        return nullptr;
    }
    tls_disabled = disabled != 0;
    Py_RETURN_NONE;
}
RT_METHOD(
    set_thread_disabled,
    py_set_thread_disabled,
    METH_O,
    PyDoc_STR("Enable or disable paal eval-frame handling for this thread.")
);


static PyObject *
py_is_thread_disabled(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    return PyBool_FromLong(tls_disabled ? 1 : 0);
}
RT_METHOD(
    is_thread_disabled,
    py_is_thread_disabled,
    METH_NOARGS,
    PyDoc_STR("Return whether paal eval-frame handling is disabled for this thread.")
);


static PyObject *
py_set_thread_self_accel(PyObject *module, PyObject *args, PyObject *kwargs)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    static char *kwlist[] = {
        const_cast<char *>("enabled"),
        const_cast<char *>("enqueue"),
        nullptr,
    };
    int enabled = 0;
    int enqueue = 1;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "p|$p:set_thread_self_accel", kwlist, &enabled, &enqueue)) {
        return nullptr;
    }
    tls_self = enabled != 0;
    tls_self_no_enqueue = (enabled != 0) && (enqueue == 0);
    Py_RETURN_NONE;
}
RT_METHOD(
    set_thread_self_accel,
    py_set_thread_self_accel,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Enable or disable live self-acceleration mode for this thread (enqueue=False suppresses new self-enqueues).")
);


// === Diagnostics (LOAD_ATTR generic-path misses, docs/50) ===


// LOAD_ATTR sites that took the generic path, {(code, offset): count}. Counted by the generic getattr helper when
// asked (one relaxed load otherwise); the dict is touched inside its critical section, which a collection or a
// finalizer running under it may suspend and resume - a plain mutex here could deadlock on a finalizer's own miss.
int diag_attr_misses = 0;
static PyObject *attr_miss_counts = nullptr;

static PyObject *
attr_miss_dict()
{
    PyObject *counts = static_cast<PyObject *>(_Py_atomic_load_ptr(&attr_miss_counts));
    if (counts == nullptr) {
        PyObject *made = PyDict_New();
        if (made == nullptr) {
            return nullptr;
        }
        PyObject *expected = nullptr;
        if (_Py_atomic_compare_exchange_ptr(&attr_miss_counts, &expected, made)) {
            counts = made;
        }
        else {
            Py_DECREF(made);
            counts = expected;
        }
    }
    return counts;
}


void
count_attr_miss(PyCodeObject *code, Py_ssize_t offset)
{
    PyObject *exc = PyErr_GetRaisedException();  // (called after a failed getattr too)
    PyObject *counts = attr_miss_dict();
    if (counts != nullptr) {
        PyRef key = PyRef::steal(Py_BuildValue("(On)", code, offset));
        if (key) {
            Py_BEGIN_CRITICAL_SECTION(counts);
            PyObject *cur = PyDict_GetItemWithError(counts, key.get());  // borrowed
            long long n = cur != nullptr ? PyLong_AsLongLong(cur) : 0;
            PyRef val = PyRef::steal(PyLong_FromLongLong(n + 1));
            if (val) {
                (void)PyDict_SetItem(counts, key.get(), val.get());
            }
            Py_END_CRITICAL_SECTION();
        }
    }
    PyErr_Clear();
    PyErr_SetRaisedException(exc);
}


static PyObject *
py_set_diagnostics(PyObject *Py_UNUSED(module), PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("attr_misses"),
        nullptr,
    };
    int attr_misses = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|p:set_diagnostics", kwlist, &attr_misses)) {
        return nullptr;
    }
    _Py_atomic_store_int_relaxed(&diag_attr_misses, attr_misses);
    Py_RETURN_NONE;
}
RT_METHOD(
    set_diagnostics,
    py_set_diagnostics,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Turn the diagnostics counters on or off (attr_misses=bool).")
);


static PyObject *
py_get_attr_misses(PyObject *Py_UNUSED(module), PyObject *args)
{
    int reset = 0;
    if (!PyArg_ParseTuple(args, "|p:get_attr_misses", &reset)) {
        return nullptr;
    }
    PyObject *counts = static_cast<PyObject *>(_Py_atomic_load_ptr(&attr_miss_counts));
    if (counts == nullptr) {
        return PyDict_New();
    }
    PyObject *copy = PyDict_Copy(counts);
    if (copy != nullptr && reset) {
        PyDict_Clear(counts);
    }
    return copy;
}
RT_METHOD(
    get_attr_misses,
    py_get_attr_misses,
    METH_VARARGS,
    PyDoc_STR("The counted LOAD_ATTR generic-path sites: {(code, offset): count}; get_attr_misses(True) resets.")
);


// === Code-state, compile-queue & native-code attachment API ===


static PyObject *
py_get_code_state(PyObject *module, PyObject *arg)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    uint64_t counter = 0;
    uint64_t native_calls = 0;
    uint64_t tier_up_at = 0;
    uint64_t deopts = 0;
    CodeStatus status = CODE_COUNTING;
    uintptr_t entry_addr = 0;
    int has_direct = 0;
    PyRef failure_reason;
    Py_ssize_t retired = 0;
    int has_code = 0;
    Py_ssize_t code_bytes = 0;
    Py_ssize_t deopt_bytes = 0;
    uint32_t site_off[DEOPT_SITES];
    uint32_t site_n[DEOPT_SITES];

    {
        RuntimeLockGuard guard;
        CodeState *code_state = find_code_state(state, code);
        counter = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->counter) : 0;
        native_calls = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) : 0;
        tier_up_at = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->tier_up_at) : 0;
        deopts = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->deopts) : 0;
        status = code_state != nullptr
            ? static_cast<CodeStatus>(cs_status(code_state)) : CODE_COUNTING;
        entry_addr = code_state != nullptr
            ? reinterpret_cast<uintptr_t>(_Py_atomic_load_ptr_acquire(&code_state->entry)) : 0;
        has_direct = code_state != nullptr && _Py_atomic_load_ptr_relaxed(&code_state->direct) != nullptr;
        failure_reason = PyRef::borrow(
            code_state != nullptr && code_state->failure_reason != nullptr ? code_state->failure_reason : Py_None);
        retired = code_state != nullptr ? code_state->retired_count : 0;
        has_code = (code_state != nullptr && code_state->code_mem != nullptr) ? 1 : 0;
        code_bytes = code_state != nullptr ? static_cast<Py_ssize_t>(code_state->active_code_bytes) : 0;
        deopt_bytes = code_state != nullptr ? static_cast<Py_ssize_t>(code_state->active_deopt_bytes) : 0;
        for (int i = 0; i < DEOPT_SITES; i++) {
            site_off[i] = code_state != nullptr
                ? _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_off[i]) : UINT32_MAX;
            site_n[i] = code_state != nullptr ? _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_n[i]) : 0;
        }
    }

    PyRef sites = PyRef::steal(PyDict_New());  // {bytecode offset: deopts there} (docs/53)
    if (!sites) {
        return nullptr;
    }
    for (int i = 0; i < DEOPT_SITES; i++) {
        if (site_off[i] == UINT32_MAX) {
            continue;
        }
        PyRef k = PyRef::steal(PyLong_FromUnsignedLong(site_off[i]));
        PyRef v = PyRef::steal(PyLong_FromUnsignedLong(site_n[i]));
        if (!k || !v || PyDict_SetItem(sites.get(), k.get(), v.get()) < 0) {
            return nullptr;
        }
    }
    return Py_BuildValue(
        "{s:K,s:K,s:K,s:K,s:K,s:O,s:O,s:s,s:O,s:n,s:O,s:O,s:n,s:n}",
        "counter", static_cast<unsigned long long>(counter),
        "native_calls", static_cast<unsigned long long>(native_calls),
        "tier_up_at", static_cast<unsigned long long>(tier_up_at),
        "deopts", static_cast<unsigned long long>(deopts),
        "entry", static_cast<unsigned long long>(entry_addr),
        "direct", has_direct ? Py_True : Py_False,
        "disabled", status == CODE_DISABLED ? Py_True : Py_False,
        "state", code_status_name(status),
        "failure_reason", failure_reason.get(),
        "retired", retired,
        "deopt_sites", sites.get(),
        "has_code", has_code ? Py_True : Py_False,
        "code_bytes", code_bytes,
        "deopt_bytes", deopt_bytes
    );
}
RT_METHOD(
    get_code_state,
    py_get_code_state,
    METH_O,
    PyDoc_STR("Return paal runtime state for a code object.")
);


// The address of a code object's RtCodeState, creating it when the code has none yet (docs/54): the state hangs
// off the code's co_extra and lives as long as the code, which the plan that bakes the address pins.
static PyObject *
py_code_state_addr(PyObject *module, PyObject *arg)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    CodeState *code_state = nullptr;
    {
        RuntimeLockGuard guard;
        code_state = get_or_create_code_state(state, reinterpret_cast<PyCodeObject *>(arg));
    }
    if (code_state == nullptr) {
        return nullptr;
    }
    return PyLong_FromUnsignedLongLong(reinterpret_cast<uintptr_t>(code_state));
}
RT_METHOD(
    code_state_addr,
    py_code_state_addr,
    METH_O,
    PyDoc_STR("The address of a code object's runtime state (created if need be): a known call's pin (docs/54).")
);


// A code's direct entry (docs/80), as the engine that made it says: the address of generated code a compiled caller
// calls with the call's window (see RtCodeState.direct), or 0 to take it away. Only for a code that is READY.
static PyObject *
py_set_direct_entry(PyObject *module, PyObject *args)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    if (!PyArg_ParseTuple(args, "O!K:set_direct_entry", &PyCode_Type, &code_obj, &addr)) {
        return nullptr;
    }
    RuntimeLockGuard guard;
    CodeState *code_state = find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
    if (code_state == nullptr || !state->installed || cs_status(code_state) != CODE_READY) {
        Py_RETURN_FALSE;
    }
    void *ptr = reinterpret_cast<void *>(static_cast<uintptr_t>(addr));
    if (
        _Py_atomic_load_ptr_acquire(&code_state->entry) == nullptr &&
        _Py_atomic_load_ptr_acquire(&code_state->saved_entry) != nullptr
    ) {
        code_state->saved_direct = ptr;
    }
    else {
        _Py_atomic_store_ptr_release(&code_state->direct, ptr);
        cs_refresh_fast(code_state);
    }
    Py_RETURN_TRUE;
}
RT_METHOD(
    set_direct_entry,
    py_set_direct_entry,
    METH_VARARGS,
    PyDoc_STR("Give a READY code its direct entry, by address (0 takes it away): docs/80.")
);


static PyObject *
py_set_frameless_entry(PyObject *module, PyObject *args)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    if (!PyArg_ParseTuple(args, "O!K:set_frameless_entry", &PyCode_Type, &code_obj, &addr)) {
        return nullptr;
    }
    RuntimeLockGuard guard;
    CodeState *code_state = find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
    if (code_state == nullptr || !state->installed || cs_status(code_state) != CODE_READY) {
        Py_RETURN_FALSE;
    }
    void *ptr = reinterpret_cast<void *>(static_cast<uintptr_t>(addr));
    if (ptr != nullptr) {
        code_state->had_frameless = 1;
    }
    if (_Py_atomic_load_ptr_acquire(&code_state->entry) == nullptr &&
            _Py_atomic_load_ptr_acquire(&code_state->saved_entry) != nullptr) {
        code_state->saved_frameless = ptr;
    }
    else {
        _Py_atomic_store_ptr_release(&code_state->frameless, ptr);
        cs_refresh_fast(code_state);
    }
    Py_RETURN_TRUE;
}
RT_METHOD(
    set_frameless_entry,
    py_set_frameless_entry,
    METH_VARARGS,
    PyDoc_STR("Give a READY code its frameless register-passing entry, by address (0 takes it away).")
);


// Quick lock-free probe of a pinned RtCodeState's frameless readiness:
//  1: has a live fast_frameless_entry
// -1: already settled at optimizing tier (READY, tier_up_at == 0, not transient, no tier-up in flight) without frameless
//  0: not yet settled (counting, queued, first-tier, or tier-up in flight)
static PyObject *
py_state_frameless_status(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    if (addr == 0) {
        return PyLong_FromLong(0);
    }
    CodeState *cs = reinterpret_cast<CodeState *>(static_cast<uintptr_t>(addr));
    if (_Py_atomic_load_ptr_acquire(&cs->fast_frameless_entry) != nullptr) {
        return PyLong_FromLong(1);
    }
    if (_Py_atomic_load_int_acquire(&cs->tier_up_queued) != TIER_UP_IDLE) {
        return PyLong_FromLong(0);
    }
    // Re-check after acquiring `tier_up_queued == TIER_UP_IDLE` so we synchronize with `finish_compile_request`
    // releasing any `set_frameless_entry` installed just before clearing `TIER_UP_IN_FLIGHT`.
    if (_Py_atomic_load_ptr_acquire(&cs->fast_frameless_entry) != nullptr) {
        return PyLong_FromLong(1);
    }
    int status = _Py_atomic_load_int_acquire(&cs->status);
    uint64_t tier_up_at = _Py_atomic_load_uint64_relaxed(&cs->tier_up_at);
    uint8_t pool = _Py_atomic_load_uint8_relaxed(&cs->active_pool);
    if (
        status == CODE_READY &&
        tier_up_at == 0 &&
        pool != CODE_POOL_TRANSIENT &&
        _Py_atomic_load_ptr_acquire(&cs->entry) != nullptr
    ) {
        return PyLong_FromLong(-1);
    }
    return PyLong_FromLong(0);
}
RT_METHOD(
    state_frameless_status,
    py_state_frameless_status,
    METH_O,
    PyDoc_STR("Probe a pinned code state's frameless status: 1=ready, -1=opt-without-frameless, 0=unsettled.")
);


static PyObject *
py_set_unboxed_entry(PyObject *module, PyObject *args)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    unsigned long long sig = 0;
    if (!PyArg_ParseTuple(args, "O!KK:set_unboxed_entry", &PyCode_Type, &code_obj, &addr, &sig)) {
        return nullptr;
    }
    UnboxedTarget *old_ub = nullptr;
    bool ok = false;
    {
        RuntimeLockGuard guard;
        CodeState *code_state = find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
        if (code_state != nullptr && state->installed && cs_status(code_state) == CODE_READY) {
            UnboxedTarget *tgt = nullptr;
            if (addr != 0 && sig != 0) {
                tgt = static_cast<UnboxedTarget *>(PyMem_RawMalloc(sizeof(*tgt)));
                if (tgt == nullptr) {
                    return PyErr_NoMemory();
                }
                tgt->entry = reinterpret_cast<void *>(static_cast<uintptr_t>(addr));
                tgt->sig = static_cast<uint64_t>(sig);
                code_state->had_frameless = 1;
                code_state->had_unboxed = 1;
            }
            old_ub = code_state->owned_unboxed_target;
            code_state->owned_unboxed_target = tgt;
            if (_Py_atomic_load_ptr_acquire(&code_state->entry) == nullptr &&
                    _Py_atomic_load_ptr_acquire(&code_state->saved_entry) != nullptr) {
                code_state->saved_unboxed_target = tgt;
            }
            else {
                _Py_atomic_store_ptr_release(&code_state->unboxed_target, tgt);
                cs_refresh_fast(code_state);
            }
            ok = true;
        }
    }
    if (old_ub != nullptr) {
        RetiredCompile retired;
        retired.unboxed_target = old_ub;
        retired.has_frameless = true;
        retired.has_unboxed = true;
        reclaim_enqueue(retired);
    }
    if (!ok) {
        Py_RETURN_FALSE;
    }
    Py_RETURN_TRUE;
}
RT_METHOD(
    set_unboxed_entry,
    py_set_unboxed_entry,
    METH_VARARGS,
    PyDoc_STR("Give a READY code its typed unboxed-int frameless entry & signature (0 takes it away).")
);


// Quick lock-free probe of a pinned RtCodeState's typed unboxed-int frameless readiness:
// >0: live signature `sig` of `fast_unboxed_target`
// -1: already settled at optimizing tier (READY, tier_up_at == 0, not transient, no tier-up in flight) without unboxed
//  0: not yet settled (counting, queued, first-tier, or tier-up in flight)
static PyObject *
py_state_unboxed_sig(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    if (addr == 0) {
        return PyLong_FromLong(0);
    }
    CodeState *cs = reinterpret_cast<CodeState *>(static_cast<uintptr_t>(addr));
    UnboxedTarget *ub =
        static_cast<UnboxedTarget *>(_Py_atomic_load_ptr_acquire(&cs->fast_unboxed_target));
    if (ub != nullptr) {
        return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(ub->sig));
    }
    if (_Py_atomic_load_int_acquire(&cs->tier_up_queued) != TIER_UP_IDLE) {
        return PyLong_FromLong(0);
    }
    ub = static_cast<UnboxedTarget *>(_Py_atomic_load_ptr_acquire(&cs->fast_unboxed_target));
    if (ub != nullptr) {
        return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(ub->sig));
    }
    int status = _Py_atomic_load_int_acquire(&cs->status);
    uint64_t tier_up_at = _Py_atomic_load_uint64_relaxed(&cs->tier_up_at);
    uint8_t pool = _Py_atomic_load_uint8_relaxed(&cs->active_pool);
    if (
        status == CODE_READY &&
        tier_up_at == 0 &&
        pool != CODE_POOL_TRANSIENT &&
        _Py_atomic_load_ptr_acquire(&cs->entry) != nullptr
    ) {
        return PyLong_FromLong(-1);
    }
    return PyLong_FromLong(0);
}
RT_METHOD(
    state_unboxed_sig,
    py_state_unboxed_sig,
    METH_O,
    PyDoc_STR("Probe a pinned code state's typed unboxed-int frameless signature: >0=sig, -1=opt-without, 0=unsettled.")
);


// What a direct entry (docs/80) is made from, of one code object: its frame's size, how many locals, how many
// arguments, where its bytecode is and where the words are that the entry reads each time - all fixed for the code's
// life - and the generation of the session that asks. `deferred`: a reference to the code needs no count.
static PyObject *
py_direct_entry_facts(PyObject *module, PyObject *arg)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    CodeState *code_state = nullptr;
    {
        RuntimeLockGuard guard;
        code_state = get_or_create_code_state(state, code);
    }
    if (code_state == nullptr) {
        return nullptr;
    }
    return Py_BuildValue(
        "{s:i,s:i,s:i,s:i,s:i,s:i,s:K,s:K,s:K,s:K,s:K,s:O,s:K}",
        "framesize", code->co_framesize,
        "nlocalsplus", code->co_nlocalsplus,
        "argcount", code->co_argcount,
        "kwonlyargcount", code->co_kwonlyargcount,
        "exact_args", static_cast<int>(code_state->exact_args),
        "direct_args", static_cast<int>(code_state->direct_args),
        "flags", static_cast<unsigned long long>(code->co_flags),
        "bytecode_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(_PyCode_CODE(code))),
        "monitoring_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(&code->_co_monitoring)),
        "tlbc_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(&code->co_tlbc)),
        "code_state_addr", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(code_state)),
        "deferred", _PyObject_HasDeferredRefcount(reinterpret_cast<PyObject *>(code)) ? Py_True : Py_False,
        "generation", static_cast<unsigned long long>(_Py_atomic_load_uint64_relaxed(&state->generation))
    );
}
RT_METHOD(
    direct_entry_facts,
    py_direct_entry_facts,
    METH_O,
    PyDoc_STR("What a code's direct entry is made from: sizes, addresses, the session's generation (docs/80).")
);


static PyObject *
py_disable_code(PyObject *module, PyObject *arg)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    RetiredCompile retired;
    bool has_retired = false;
    {
        RuntimeLockGuard guard;
        CodeState *code_state = get_or_create_code_state(state, code);
        if (code_state == nullptr) {
            return nullptr;
        }
        Py_CLEAR(code_state->hookless_func_wref);
        if (code_state->code_mem != nullptr) {
            CodeMemory *old_cm = reinterpret_cast<CodeMemory *>(code_state->code_mem);
            retired.code_mem = code_state->code_mem;
            retired.metadata = code_state->metadata;
            retired.unboxed_target = code_state->owned_unboxed_target;
            retired.addr_start = reinterpret_cast<uintptr_t>(old_cm->addr);
            retired.addr_end = retired.addr_start + old_cm->size;
            retired.code_bytes = old_cm->map_size;
            retired.deopt_bytes = code_state->active_deopt_bytes;
            retired.has_frameless = (code_state->had_frameless != 0);
            retired.has_unboxed = (code_state->had_unboxed != 0);
            code_state->code_mem = nullptr;
            code_state->metadata = nullptr;
            code_state->owned_unboxed_target = nullptr;
            code_state->had_frameless = 0;
            code_state->had_unboxed = 0;
            code_state->retired_count++;
            live_list_unlink(code_state);
            has_retired = true;
        }
        cs_set_status(code_state, CODE_DISABLED);
        _Py_atomic_store_uint8_release(&code_state->cold_probe_state, 0);
        _Py_atomic_store_ptr_release(&code_state->saved_entry, nullptr);
        code_state->saved_direct = nullptr;
        code_state->saved_frameless = nullptr;
        code_state->saved_unboxed_target = nullptr;
        _Py_atomic_store_ptr_release(&code_state->active_dep_valid, nullptr);
        _Py_atomic_store_uint64_relaxed(&code_state->detached_calls, 0);
        _Py_atomic_store_int64_relaxed(&code_state->deopt_window_start_ns, 0);
        _Py_atomic_store_uint64_relaxed(
            &code_state->deopt_window_base,
            _Py_atomic_load_uint64_relaxed(&code_state->deopts)
        );
        _Py_atomic_store_int64_relaxed(&code_state->last_storm_ns, 0);
        _Py_atomic_store_uint32_relaxed(&code_state->storm_recompiles, 0);
        code_state->detached_for_storm = 0;
        _Py_atomic_store_ptr_release(&code_state->direct, nullptr);
        _Py_atomic_store_ptr_release(&code_state->frameless, nullptr);
        _Py_atomic_store_ptr_release(&code_state->unboxed_target, nullptr);
        _Py_atomic_store_ptr_release(&code_state->entry, nullptr);
        cs_refresh_fast(code_state);
    }
    if (has_retired) {
        reclaim_enqueue(retired);
    }
    Py_RETURN_NONE;
}
RT_METHOD(
    disable_code,
    py_disable_code,
    METH_O,
    PyDoc_STR("Disable paal runtime handling for a code object.")
);


static PyObject *
py_enqueue_compile_request(PyObject *module, PyObject *arg)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    PyObject *sync_cb = nullptr;
    {
        RuntimeLockGuard guard;
        CodeState *code_state = get_or_create_code_state(state, code);
        if (code_state == nullptr) {
            return nullptr;
        }
        if (!cs_claim_status(code_state, CODE_COUNTING, CODE_QUEUED)) {
            Py_RETURN_FALSE;
        }
        if (enqueue_code_locked(state, nullptr, code, false, nullptr) < 0) {
            return nullptr;
        }
        if (state->installed && state->sync_callback != nullptr && !tls_disabled) {
            sync_cb = Py_NewRef(state->sync_callback);
        }
    }
    if (sync_cb != nullptr && !invoke_sync_callback(sync_cb)) {
        return nullptr;
    }
    Py_RETURN_TRUE;
}
RT_METHOD(
    enqueue_compile_request,
    py_enqueue_compile_request,
    METH_O,
    PyDoc_STR("Queue a code object for compilation.")
);


// The number of code objects waiting in the compile queues (user + self, or user only when user_only=True).
static PyObject *
py_get_compile_queue_length(PyObject *module, PyObject *args, PyObject *kwargs)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    static char *kwlist[] = {
        const_cast<char *>("user_only"),
        nullptr,
    };
    int user_only = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|$p:get_compile_queue_length", kwlist, &user_only)) {
        return nullptr;
    }
    Py_ssize_t n = 0;
    {
        RuntimeLockGuard guard;
        n = state->compile_queue.len + state->tier_up_queue.len;
        if (!user_only) {
            n += state->self_compile_queue.len + state->self_tier_up_queue.len;
        }
    }
    return PyLong_FromSsize_t(n);
}
RT_METHOD(
    get_compile_queue_length,
    py_get_compile_queue_length,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("The number of code objects waiting in the compile queue (optionally user_only=True).")
);


static PyObject *
py_get_queue_stats(PyObject *module, PyObject *Py_UNUSED(args))
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    Py_ssize_t uc = 0;
    Py_ssize_t ut = 0;
    Py_ssize_t sc = 0;
    Py_ssize_t st = 0;
    {
        RuntimeLockGuard guard;
        uc = state->compile_queue.len;
        ut = state->tier_up_queue.len;
        sc = state->self_compile_queue.len;
        st = state->self_tier_up_queue.len;
    }
    return Py_BuildValue(
        "{s:n,s:n,s:n,s:n}",
        "user_compile", uc,
        "user_tier_up", ut,
        "self_compile", sc,
        "self_tier_up", st
    );
}
RT_METHOD(
    get_queue_stats,
    py_get_queue_stats,
    METH_NOARGS,
    PyDoc_STR("Return per-queue lengths for user and self-accel compile/tier-up queues.")
);


// A tier-up asked for from outside the hook (docs/50): the runtime re-queues an optimized caller when a callee its
// plans waited on has compiled. Only a READY code; any armed natural tier-up is disarmed, this one standing in for it.
static PyObject *
py_request_tier_up(PyObject *module, PyObject *arg)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    PyObject *sync_cb = nullptr;
    {
        RuntimeLockGuard guard;
        CodeState *code_state = find_code_state(state, code);
        if (code_state == nullptr || !state->installed || cs_status(code_state) != CODE_READY) {
            Py_RETURN_FALSE;
        }
        _Py_atomic_store_uint64_relaxed(&code_state->tier_up_at, 0);
        cs_refresh_fast(code_state);
        bool is_self = (_Py_atomic_load_uint8_relaxed(&code_state->self_code) == 1);
        if (enqueue_code_locked(state, code_state, code, true, nullptr, true, is_self) < 0) {
            return nullptr;
        }
        if (state->sync_callback != nullptr && !tls_disabled) {
            sync_cb = Py_NewRef(state->sync_callback);
        }
    }
    if (sync_cb != nullptr && !invoke_sync_callback(sync_cb)) {
        return nullptr;
    }
    Py_RETURN_TRUE;
}
RT_METHOD(
    request_tier_up,
    py_request_tier_up,
    METH_O,
    PyDoc_STR("Queue an optimizing recompile of a READY code.")
);


// Arm (or, with 0, disarm) a READY code's recompile request without attaching anything: it is queued once the code
// has been entered natively `threshold` more times. For an engine that looked at a code again and found nothing to
// recompile it for yet (paal.engines) - attach_code arms the same counter for one it does recompile.
static PyObject *
py_arm_tier_up(PyObject *module, PyObject *args)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long threshold = 0;
    if (!PyArg_ParseTuple(args, "O!K:arm_tier_up", &PyCode_Type, &code_obj, &threshold)) {
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);
    RuntimeLockGuard guard;
    CodeState *code_state = find_code_state(state, code);
    if (code_state == nullptr || !state->installed || cs_status(code_state) != CODE_READY) {
        Py_RETURN_FALSE;
    }
    _Py_atomic_store_uint64_relaxed(
        &code_state->tier_up_at,
        threshold ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + threshold : 0
    );
    cs_refresh_fast(code_state);
    Py_RETURN_TRUE;
}
RT_METHOD(
    arm_tier_up,
    py_arm_tier_up,
    METH_VARARGS,
    PyDoc_STR("Arm a READY code's recompile request for `threshold` native entries from now (0: disarm).")
);


static PyObject *
py_take_compile_request(PyObject *module, PyObject *args, PyObject *kwargs)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    static char *kwlist[] = {
        const_cast<char *>("timeout"),
        nullptr,
    };
    PyObject *timeout = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|O:take_compile_request", kwlist, &timeout)) {
        return nullptr;
    }
    (void)timeout;

    CompileRequest request;
    {
        RuntimeLockGuard guard;
        request = take_compile_request_locked(state);
    }
    origin_clear(&request.origin);

    if (request.code == nullptr) {
        Py_RETURN_NONE;
    }
    return reinterpret_cast<PyObject *>(request.code);
}
RT_METHOD(
    take_compile_request,
    py_take_compile_request,
    METH_VARARGS | METH_KEYWORDS,
    PyDoc_STR("Take one queued code object for compilation, or None.")
);


// The next request with where it came from (docs/63): (code, function_ref, globals_addr, builtins_addr) - a weak
// reference to the function of the frame it was made for, and the addresses of that frame's globals and builtins;
// None, 0, 0 for a request made from outside the hook - or None with nothing queued. Everything that can fail is made
// before the request is taken: a request is never lost to a failed allocation.
static PyObject *
py_take_compile_request_with_origin(PyObject *module, PyObject *Py_UNUSED(args))
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyRef result = PyRef::steal(PyTuple_New(4));
    if (!result) {
        return nullptr;
    }

    CompileRequest request;
    {
        RuntimeLockGuard guard;
        request = take_compile_request_locked(state);
    }

    if (request.code == nullptr) {
        Py_RETURN_NONE;
    }

    PyObject *globals_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.globals_addr));
    PyObject *builtins_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.builtins_addr));
    if (globals_addr == nullptr || builtins_addr == nullptr) {
        // (no memory for two ints: the request is handed over all the same, as one from outside the hook)
        PyErr_Clear();
        Py_CLEAR(globals_addr);
        Py_CLEAR(builtins_addr);
        origin_clear(&request.origin);
    }
    PyObject *items[4] = {
        reinterpret_cast<PyObject *>(request.code),
        request.origin.function_ref,
        globals_addr != nullptr ? globals_addr : PyLong_FromLong(0),
        builtins_addr != nullptr ? builtins_addr : PyLong_FromLong(0),
    };
    for (Py_ssize_t i = 0; i < 4; i++) {
        PyTuple_SET_ITEM(result.get(), i, items[i] != nullptr ? items[i] : Py_NewRef(Py_None));
    }
    return result.release();
}
RT_METHOD(
    take_compile_request_with_origin,
    py_take_compile_request_with_origin,
    METH_NOARGS,
    nullptr
);


static PyObject *
py_take_compile_request_for_worker(PyObject *module, PyObject *Py_UNUSED(args))
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyRef result = PyRef::steal(PyTuple_New(6));
    if (!result) {
        return nullptr;
    }

    bool was_tier_up = false;
    bool was_self = false;
    CompileRequest request;
    {
        RuntimeLockGuard guard;
        request = take_compile_request_locked(state, true, &was_tier_up, &was_self);
    }

    if (request.code == nullptr) {
        Py_RETURN_NONE;
    }

    PyObject *globals_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.globals_addr));
    PyObject *builtins_addr = PyLong_FromVoidPtr(reinterpret_cast<void *>(request.origin.builtins_addr));
    if (globals_addr == nullptr || builtins_addr == nullptr) {
        PyErr_Clear();
        Py_CLEAR(globals_addr);
        Py_CLEAR(builtins_addr);
        origin_clear(&request.origin);
    }
    PyObject *items[6] = {
        reinterpret_cast<PyObject *>(request.code),
        request.origin.function_ref,
        globals_addr != nullptr ? globals_addr : PyLong_FromLong(0),
        builtins_addr != nullptr ? builtins_addr : PyLong_FromLong(0),
        Py_NewRef(was_tier_up ? Py_True : Py_False),
        Py_NewRef(was_self ? Py_True : Py_False),
    };
    for (Py_ssize_t i = 0; i < 6; i++) {
        PyTuple_SET_ITEM(result.get(), i, items[i] != nullptr ? items[i] : Py_NewRef(Py_None));
    }
    return result.release();
}
RT_METHOD(
    take_compile_request_for_worker,
    py_take_compile_request_for_worker,
    METH_NOARGS,
    nullptr
);


// Release the in-flight tier-up lock for a code object once a worker finishes serving it; if an explicit tier-up
// request arrived while it was compiling (PAAL_TIER_UP_REQUEUE), re-enqueue it atomically.
static PyObject *
py_finish_compile_request(PyObject *module, PyObject *arg)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    RuntimeLockGuard guard;
    CodeState *code_state = find_code_state(state, code);
    if (code_state != nullptr) {
        int cur_q = _Py_atomic_load_int_acquire(&code_state->tier_up_queued);
        if (cur_q == TIER_UP_REQUEUE &&
                state->installed && cs_status(code_state) == CODE_READY) {
            _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_IDLE);
            bool is_self = (_Py_atomic_load_uint8_relaxed(&code_state->self_code) == 1);
            if (enqueue_code_locked(state, code_state, code, true, nullptr, false, is_self) < 0) {
                PyErr_Clear();
                cs_restore_detached_locked(code_state);
            }
        }
        else if (cur_q >= TIER_UP_IN_FLIGHT) {
            _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_IDLE);
            cs_restore_detached_locked(code_state);
        }
    }
    Py_RETURN_NONE;
}
RT_METHOD(
    finish_compile_request,
    py_finish_compile_request,
    METH_O,
    nullptr
);


// Re-enqueue a compile request that was cooperatively cancelled mid-flight (e.g. before os.fork() or shutdown)
// so it does not remain stranded in CODE_QUEUED or TIER_UP_IN_FLIGHT.
static PyObject *
py_requeue_compile_request(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs < 3 || nargs > 6) {
        PyErr_SetString(
            PyExc_TypeError,
            "requeue_compile_request(code, is_tier_up, is_self, function_ref=None, globals_addr=0, builtins_addr=0)"
        );
        return nullptr;
    }
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(args[0])) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    int is_tier_up_i = PyObject_IsTrue(args[1]);
    if (is_tier_up_i < 0) {
        return nullptr;
    }
    int is_self_i = PyObject_IsTrue(args[2]);
    if (is_self_i < 0) {
        return nullptr;
    }

    PyObject *func_ref = (nargs >= 4 && args[3] != Py_None) ? args[3] : nullptr;
    uintptr_t globals_addr = 0;
    uintptr_t builtins_addr = 0;
    if (nargs >= 5 && args[4] != Py_None) {
        void *p = PyLong_AsVoidPtr(args[4]);
        if (p == nullptr && PyErr_Occurred()) {
            return nullptr;
        }
        globals_addr = reinterpret_cast<uintptr_t>(p);
    }
    if (nargs >= 6 && args[5] != Py_None) {
        void *p = PyLong_AsVoidPtr(args[5]);
        if (p == nullptr && PyErr_Occurred()) {
            return nullptr;
        }
        builtins_addr = reinterpret_cast<uintptr_t>(p);
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(args[0]);
    bool is_tier_up = (is_tier_up_i != 0);
    bool is_self = (is_self_i != 0);
    RequestOrigin origin = {
        func_ref != nullptr ? Py_NewRef(func_ref) : nullptr,
        globals_addr,
        builtins_addr,
    };
    bool requeued = false;
    {
        RuntimeLockGuard guard;
        if (state->installed) {
            CodeState *code_state = find_code_state(state, code);
            if (code_state != nullptr) {
                if (is_tier_up) {
                    int cur_q = _Py_atomic_load_int_acquire(&code_state->tier_up_queued);
                    if (cur_q >= TIER_UP_IN_FLIGHT && cs_status(code_state) == CODE_READY) {
                        _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_IDLE);
                        if (enqueue_code_locked(state, code_state, code, true, &origin, false, is_self) == 0) {
                            requeued = true;
                        }
                        else {
                            PyErr_Clear();
                            cs_restore_detached_locked(code_state);
                        }
                    }
                }
                else if (cs_status(code_state) == CODE_QUEUED) {
                    if (enqueue_code_locked(state, code_state, code, false, &origin, false, is_self) == 0) {
                        requeued = true;
                    }
                    else {
                        PyErr_Clear();
                        cs_set_status(code_state, CODE_COUNTING);
                        cs_refresh_fast(code_state);
                    }
                }
            }
        }
    }
    origin_clear(&origin);
    return PyBool_FromLong(requeued ? 1 : 0);
}
RT_METHOD(
    requeue_compile_request,
    py_requeue_compile_request,
    METH_FASTCALL,
    nullptr
);


static PyObject *
py_mark_failed(PyObject *module, PyObject *args)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *code_obj = nullptr;
    PyObject *reason = Py_None;
    if (!PyArg_ParseTuple(args, "O|O:mark_failed", &code_obj, &reason)) {
        return nullptr;
    }
    if (!PyCode_Check(code_obj)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);

    RetiredCompile retired;
    bool has_retired = false;
    {
        RuntimeLockGuard guard;
        CodeState *code_state = get_or_create_code_state(state, code);
        if (code_state == nullptr) {
            return nullptr;
        }

        if (code_state->code_mem != nullptr) {
            CodeMemory *old_cm = reinterpret_cast<CodeMemory *>(code_state->code_mem);
            retired.code_mem = code_state->code_mem;
            retired.metadata = code_state->metadata;
            retired.unboxed_target = code_state->owned_unboxed_target;
            retired.addr_start = reinterpret_cast<uintptr_t>(old_cm->addr);
            retired.addr_end = retired.addr_start + old_cm->size;
            retired.code_bytes = old_cm->map_size;
            retired.deopt_bytes = code_state->active_deopt_bytes;
            retired.has_frameless = (code_state->had_frameless != 0);
            retired.has_unboxed = (code_state->had_unboxed != 0);
            code_state->code_mem = nullptr;
            code_state->metadata = nullptr;
            code_state->owned_unboxed_target = nullptr;
            code_state->had_frameless = 0;
            code_state->had_unboxed = 0;
            code_state->retired_count++;
            live_list_unlink(code_state);
            has_retired = true;
        }

        Py_INCREF(reason);
        Py_XSETREF(code_state->failure_reason, reason);
        Py_CLEAR(code_state->hookless_func_wref);
        cs_set_status(code_state, CODE_FAILED);
        _Py_atomic_store_uint8_release(&code_state->cold_probe_state, 0);
        _Py_atomic_store_ptr_release(&code_state->saved_entry, nullptr);
        code_state->saved_direct = nullptr;
        code_state->saved_frameless = nullptr;
        code_state->saved_unboxed_target = nullptr;
        _Py_atomic_store_ptr_release(&code_state->active_dep_valid, nullptr);
        _Py_atomic_store_uint64_relaxed(&code_state->detached_calls, 0);
        _Py_atomic_store_int64_relaxed(&code_state->deopt_window_start_ns, 0);
        _Py_atomic_store_uint64_relaxed(
            &code_state->deopt_window_base,
            _Py_atomic_load_uint64_relaxed(&code_state->deopts)
        );
        _Py_atomic_store_int64_relaxed(&code_state->last_storm_ns, 0);
        _Py_atomic_store_uint32_relaxed(&code_state->storm_recompiles, 0);
        code_state->detached_for_storm = 0;
        _Py_atomic_store_ptr_release(&code_state->direct, nullptr);
        _Py_atomic_store_ptr_release(&code_state->frameless, nullptr);
        _Py_atomic_store_ptr_release(&code_state->unboxed_target, nullptr);
        _Py_atomic_store_ptr_release(&code_state->entry, nullptr);
        cs_refresh_fast(code_state);
    }
    if (has_retired) {
        reclaim_enqueue(retired);
    }
    Py_RETURN_NONE;
}
RT_METHOD(
    mark_failed,
    py_mark_failed,
    METH_VARARGS,
    PyDoc_STR("Mark a code object as failed.")
);


static PyObject *
py_attach_code(PyObject *module, PyObject *args)
{
    RtState *state = get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *code_obj = nullptr;
    PyObject *mem_obj = nullptr;
    unsigned long long entry_offset = 0;
    PyObject *metadata = Py_None;
    unsigned long long tier_up_threshold = 0;
    int run_under_monitoring = 0;
    unsigned long long dep_valid_addr = 0;
    unsigned long long deopt_bytes = 0;
    if (!PyArg_ParseTuple(
        args,
        "OOK|OKpKK:attach_code",
        &code_obj,
        &mem_obj,
        &entry_offset,
        &metadata,
        &tier_up_threshold,
        &run_under_monitoring,
        &dep_valid_addr,
        &deopt_bytes
    )) {
        return nullptr;
    }
    if (!PyCode_Check(code_obj)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    if (!PyObject_TypeCheck(mem_obj, state->code_memory_type)) {
        PyErr_SetString(PyExc_TypeError, "expected a CodeMemory object");
        return nullptr;
    }

    CodeMemory *mem = reinterpret_cast<CodeMemory *>(mem_obj);
    if (!mem->executable) {
        PyErr_SetString(PyExc_RuntimeError, "CodeMemory must be executable before attach");
        return nullptr;
    }
    if (entry_offset >= mem->size) {
        PyErr_SetString(PyExc_ValueError, "entry offset exceeds CodeMemory bounds");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);
    void *entry = static_cast<char *>(mem->addr) + static_cast<size_t>(entry_offset);

    RetiredCompile retired;
    bool has_retired = false;
    PyRef stashed_hookless_wref;
    CodeState *attached_code_state = nullptr;
    {
        RuntimeLockGuard guard;
        CodeState *code_state = get_or_create_code_state(state, code);
        if (code_state == nullptr) {
            return nullptr;
        }
        attached_code_state = code_state;
        stashed_hookless_wref = PyRef::steal(code_state->hookless_func_wref);
        code_state->hookless_func_wref = nullptr;
        if (code_state->code_mem != nullptr) {
            // A re-attach (tier-up, bounded re-tier, storm, dep invalidation, or fresh session): move the superseded
            // (code_mem, metadata, owned_unboxed_target) bundle to Design A deferred reclamation once rt_lock drops.
            CodeMemory *old_cm = reinterpret_cast<CodeMemory *>(code_state->code_mem);
            retired.code_mem = code_state->code_mem;
            retired.metadata = code_state->metadata;
            retired.unboxed_target = code_state->owned_unboxed_target;
            retired.addr_start = reinterpret_cast<uintptr_t>(old_cm->addr);
            retired.addr_end = retired.addr_start + old_cm->size;
            retired.code_bytes = old_cm->map_size;
            retired.deopt_bytes = code_state->active_deopt_bytes;
            retired.has_frameless = (code_state->had_frameless != 0);
            retired.has_unboxed = (code_state->had_unboxed != 0);
            code_state->code_mem = nullptr;
            code_state->metadata = nullptr;
            code_state->owned_unboxed_target = nullptr;
            code_state->retired_count++;
            has_retired = true;
        }

        Py_INCREF(mem_obj);
        Py_INCREF(metadata);
        code_state->code_mem = mem_obj;
        code_state->metadata = metadata;
        code_state->had_frameless = 0;
        code_state->had_unboxed = 0;
        _Py_atomic_store_uint8_release(&code_state->active_pool, mem->pool);
        _Py_atomic_store_uint8_release(&code_state->cold_probe_state, 0);
        _Py_atomic_store_uint64_relaxed(&code_state->last_used_ns, reclaim_now_ns());
        Py_CLEAR(code_state->failure_reason);
        // arm tier-up: recompile-with-specialization once native_calls climbs by `tier_up_threshold` from here
        // (0 = never, e.g. the specialized recompile itself, which must not re-tier).
        _Py_atomic_store_uint64_relaxed(
            &code_state->tier_up_at,
            tier_up_threshold ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + tier_up_threshold : 0
        );
        _Py_atomic_store_int_relaxed(&code_state->run_under_monitoring, run_under_monitoring);
        if (run_under_monitoring != 0) {
            _Py_atomic_store_int_release(&any_monitoring_mark, 1);
        }
        // (the direct entry was the replaced code's own: the engine gives this code its own, if it makes one)
        bool was_storm_detached =
            (_Py_atomic_load_ptr_acquire(&code_state->saved_entry) != nullptr && code_state->detached_for_storm != 0);
        _Py_atomic_store_ptr_release(&code_state->saved_entry, nullptr);
        code_state->saved_direct = nullptr;
        code_state->saved_frameless = nullptr;
        code_state->saved_unboxed_target = nullptr;
        code_state->detached_for_storm = 0;
        _Py_atomic_store_uint64_relaxed(&code_state->detached_calls, 0);
        uint64_t cur_deopts = _Py_atomic_load_uint64_relaxed(&code_state->deopts);
        _Py_atomic_store_uint64_relaxed(&code_state->deopts_at_attach, cur_deopts);
        _Py_atomic_store_uint64_relaxed(&code_state->deopt_window_base, cur_deopts);
        _Py_atomic_store_int64_relaxed(&code_state->deopt_window_start_ns, 0);
        if (was_storm_detached) {
            uint32_t sr = _Py_atomic_load_uint32_relaxed(&code_state->storm_recompiles);
            if (sr < 16) {
                _Py_atomic_store_uint32_relaxed(&code_state->storm_recompiles, sr + 1);
            }
        }
        _Py_atomic_store_ptr_release(
            &code_state->active_dep_valid,
            reinterpret_cast<uint64_t *>(static_cast<uintptr_t>(dep_valid_addr)));
        _Py_atomic_store_ptr_release(&code_state->direct, nullptr);
        _Py_atomic_store_ptr_release(&code_state->frameless, nullptr);
        _Py_atomic_store_ptr_release(&code_state->unboxed_target, nullptr);
        // publish: entry before status (release), so a lock-free reader that sees READY sees this entry or a newer one
        _Py_atomic_store_ptr_release(&code_state->entry, entry);
        if (!_Py_atomic_load_int_acquire(&state->installed)) {
            // Attached outside any active session (e.g. before install(), after an earlier session shut down): stamp
            // UINT64_MAX (matching state->generation == 0 before the first install) so an upcoming install(fresh=True)
            // adopts this newly attached code instead of discarding it as belonging to the prior uninstalled engine.
            _Py_atomic_store_uint64_relaxed(&code_state->generation, UINT64_MAX);
        }
        cs_set_status(code_state, CODE_READY);
        cs_refresh_fast(code_state);
        live_list_update(code_state, mem->map_size, static_cast<size_t>(deopt_bytes));
    }

    if (stashed_hookless_wref && _Py_atomic_load_int_relaxed(&state->hookless)) {
        hookless_queue_func_wref(state, attached_code_state, stashed_hookless_wref.get());
    }
    stashed_hookless_wref.reset();

    if (has_retired) {
        reclaim_enqueue(retired);
    }

    Py_RETURN_NONE;
}
RT_METHOD(
    attach_code,
    py_attach_code,
    METH_VARARGS,
    PyDoc_STR("Attach executable native code to a code object.")
);


// === Low-level testing helpers ===


static PyObject * _Py_NO_SANITIZE_FUNCTION
py_call_u64_func(PyObject *module, PyObject *arg)
{
    if (get_state(module) == nullptr) {
        return nullptr;
    }
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    if (addr == 0) {
        PyErr_SetString(PyExc_ValueError, "function address must be nonzero");
        return nullptr;
    }
    typedef uint64_t (*u64_func_t)();
    u64_func_t func = reinterpret_cast<u64_func_t>(static_cast<uintptr_t>(addr));
    uint64_t result = func();
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(result));
}
RT_METHOD(
    call_u64_func,
    py_call_u64_func,
    METH_O,
    PyDoc_STR("Call a no-argument native function returning uint64_t.")
);


// === Module method table, lifecycle slots & init ===


static void
clear_pyobj_freelist(struct _Py_freelist *fl, bool disable)
{
    while (fl->freelist != nullptr) {
        PyObject *op = static_cast<PyObject *>(fl->freelist);
        fl->freelist = *reinterpret_cast<void **>(op);
        fl->size--;
        Py_TYPE(op)->tp_free(op);
    }
    if (disable) {
        fl->size = -1;
    }
}


static PyObject *
py_drain_thread_freelists(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs > 2) {
        PyErr_SetString(PyExc_TypeError, "drain_thread_freelists() takes at most 2 arguments (disable, max_wait_ms)");
        return nullptr;
    }
    bool disable = false;
    long max_wait_ms = 0;
    if (nargs >= 1) {
        int d = PyObject_IsTrue(args[0]);
        if (d < 0) {
            return nullptr;
        }
        disable = (d != 0);
    }
    if (nargs >= 2) {
        max_wait_ms = PyLong_AsLong(args[1]);
        if (max_wait_ms == -1 && PyErr_Occurred()) {
            return nullptr;
        }
        if (max_wait_ms < 0) {
            max_wait_ms = 0;
        }
    }

    auto *tstate = reinterpret_cast<_PyThreadStateImpl *>(PyThreadState_Get());
    struct _Py_freelists *fls = &tstate->freelists;
    for (int i = 0; i < PyTuple_MAXSAVESIZE; i++) {
        clear_pyobj_freelist(&fls->tuples[i], disable);
    }
    clear_pyobj_freelist(&fls->lists, disable);
    clear_pyobj_freelist(&fls->dicts, disable);
    clear_pyobj_freelist(&fls->list_iters, disable);
    clear_pyobj_freelist(&fls->tuple_iters, disable);
    clear_pyobj_freelist(&fls->slices, disable);
    clear_pyobj_freelist(&fls->contexts, disable);
    clear_pyobj_freelist(&fls->async_gens, disable);
    clear_pyobj_freelist(&fls->async_gen_asends, disable);
    clear_pyobj_freelist(&fls->futureiters, disable);
    clear_pyobj_freelist(&fls->pycfunctionobject, disable);
    clear_pyobj_freelist(&fls->pycmethodobject, disable);
    clear_pyobj_freelist(&fls->pymethodobjects, disable);
    clear_pyobj_freelist(&fls->floats, disable);
    clear_pyobj_freelist(&fls->complexes, disable);
    clear_pyobj_freelist(&fls->ints, disable);
    clear_pyobj_freelist(&fls->ranges, disable);
    clear_pyobj_freelist(&fls->range_iters, disable);

    if (max_wait_ms > 0 && tstate->qsbr != nullptr && tstate->qsbr->shared != nullptr) {
        struct _qsbr_shared *shared = tstate->qsbr->shared;
        // Bump wr_seq by 2 so even the final <80 KiB tail of freed pages has qsbr_goal <= wr_seq.
        uint64_t goal = _Py_atomic_add_uint64(&shared->wr_seq, 2) + 2;
        Py_BEGIN_ALLOW_THREADS
        for (long waited = 0; waited < max_wait_ms; waited++) {
            bool all_ok = true;
            PyMutex_Lock(&shared->mutex);
            Py_ssize_t sz = shared->size;
            struct _qsbr_pad *arr = shared->array;
            for (Py_ssize_t k = 0; k < sz; k++) {
                uint64_t s = _Py_atomic_load_uint64_relaxed(&arr[k].qsbr.seq);
                if (s != 0 && static_cast<int64_t>(s - goal) < 0) {
                    all_ok = false;
                    break;
                }
            }
            PyMutex_Unlock(&shared->mutex);
            if (all_ok) {
                // Publish the verified safe read sequence so `_Py_qsbr_poll()` succeeds immediately via its fast path
                // `goal <= shared->rd_seq` during `_mi_heap_destroy_pages()`, even if another thread re-attaches
                // between this call returning and thread teardown.
                uint64_t rd = _Py_atomic_load_uint64_relaxed(&shared->rd_seq);
                while (static_cast<int64_t>(goal - rd) > 0 &&
                       !_Py_atomic_compare_exchange_uint64(&shared->rd_seq, &rd, goal)) {
                }
                break;
            }
            usleep(1000);
        }
        Py_END_ALLOW_THREADS
    }

    Py_RETURN_NONE;
}
RT_METHOD(
    drain_thread_freelists,
    py_drain_thread_freelists,
    METH_FASTCALL,
    PyDoc_STR("Drain this thread's CPython PyObject freelists (optionally disabling them and awaiting QSBR).")
);


static int
flags_to_kind(int flags) noexcept
{
    constexpr int call_mask = METH_VARARGS | METH_KEYWORDS | METH_NOARGS | METH_O | METH_FASTCALL | METH_METHOD;
    const int call = flags & call_mask;
    if (call == METH_NOARGS || call == METH_O || call == METH_VARARGS) {
        return 0;
    }
    if (call == (METH_VARARGS | METH_KEYWORDS)) {
        return 1;
    }
    if (call == METH_FASTCALL) {
        return 2;
    }
    if (call == (METH_FASTCALL | METH_KEYWORDS)) {
        return 3;
    }
    return -1;
}


PyMethodDef *
collect_module_methods()
{
    static std::once_flag once;
    static std::vector<PyMethodDef> methods;
    static std::string init_error;

    std::call_once(once, []() {
        try {
            std::vector<const MethodReg *> regs;
            for (const MethodReg *r = MethodReg::head(); r != nullptr; r = r->next) {
                regs.push_back(r);
            }
            std::sort(regs.begin(), regs.end(), [](const MethodReg *a, const MethodReg *b) {
                return std::strcmp(a->def.ml_name, b->def.ml_name) < 0;
            });

            methods.reserve(regs.size() + 1);
            for (size_t i = 0; i < regs.size(); ++i) {
                const MethodReg *r = regs[i];
                if (i > 0 && std::strcmp(regs[i - 1]->def.ml_name, r->def.ml_name) == 0) {
                    init_error = std::string("duplicate _rt method registration: ") + r->def.ml_name;
                    methods.clear();
                    return;
                }
                if (flags_to_kind(r->def.ml_flags) != r->expected_kind) {
                    init_error = std::string("_rt method flags do not match C signature: ") + r->def.ml_name;
                    methods.clear();
                    return;
                }
                methods.push_back(r->def);
            }
            methods.push_back(PyMethodDef{nullptr, nullptr, 0, nullptr});
        } catch (...) {
            init_error = "out of memory collecting _rt methods";
            methods.clear();
        }
    });

    if (!init_error.empty()) {
        PyErr_SetString(PyExc_RuntimeError, init_error.c_str());
        return nullptr;
    }
    return methods.data();
}


static int
rt_exec(PyObject *module)
{
    // python.hh pins the headers we build against, but not the interpreter that loads us: the extension's ABI tag
    // (cpython-315t) is shared by every 3.15.x free-threaded release, whose internal layouts may differ. Refuse to load
    // anywhere but the pinned release rather than misread its structs.
    if (Py_Version != RT_PY_VERSION_HEX) {
        PyErr_Format(
            PyExc_ImportError,
            "paal._rt is pinned to CPython " RT_PY_VERSION " (free-threaded) but is being loaded by %s",
            Py_GetVersion()
        );
        return -1;
    }

    PyMethodDef *methods = collect_module_methods();
    if (methods == nullptr || PyModule_AddFunctions(module, methods) < 0) {
        return -1;
    }

    if (find_default_function_vectorcall() < 0) {
        return -1;
    }

    RtState *state = get_state(module);
    if (state == nullptr) {
        return -1;
    }

    state->installed = 0;
    _Py_atomic_store_ptr_relaxed(&state->interp, nullptr);
    state->previous_eval_frame = nullptr;
    state->generation = 0;
    state->compile_queue = CodeQueue{};
    state->tier_up_queue = CodeQueue{};
    state->self_compile_queue = CodeQueue{};
    state->self_tier_up_queue = CodeQueue{};
    state->tier_up_streak = 0;
    state->self_tier_up_streak = 0;
    state->self_user_streak = 0;
    state->threshold = 10;
    state->effective_threshold = 10;
    state->self_threshold = 200;
    state->self_max_bytecode = 4096;
    state->self_interleave = 0;
    state->self_prefixes = nullptr;
    state->storm_window_ns = DEOPT_WINDOW_DEFAULT_NS;
    state->call_stats = 0;
    state->code_memory_type = nullptr;
    state->raw_words_type = nullptr;
    state->profile_store_type = nullptr;
    state->swap_pending = nullptr;
    state->self_swap_pending = nullptr;
    state->next_active = nullptr;

    reclaim_init();

    state->code_memory_type = reinterpret_cast<PyTypeObject *>(PyType_FromModuleAndSpec(
        module,
        &code_memory_spec,
        nullptr
    ));
    if (state->code_memory_type == nullptr) {
        return -1;
    }

    if (PyModule_AddObjectRef(module, "CodeMemory", reinterpret_cast<PyObject *>(state->code_memory_type)) < 0) {
        return -1;
    }

    state->raw_words_type = reinterpret_cast<PyTypeObject *>(PyType_FromModuleAndSpec(
        module,
        &raw_words_spec,
        nullptr
    ));
    if (state->raw_words_type == nullptr) {
        return -1;
    }

    if (PyModule_AddObjectRef(module, "RawWords", reinterpret_cast<PyObject *>(state->raw_words_type)) < 0) {
        return -1;
    }

    state->profile_store_type = reinterpret_cast<PyTypeObject *>(PyType_FromModuleAndSpec(
        module,
        &profile_store_spec,
        nullptr
    ));
    if (state->profile_store_type == nullptr) {
        return -1;
    }

    if (PyModule_AddObjectRef(module, "ProfileStore", reinterpret_cast<PyObject *>(state->profile_store_type)) < 0) {
        return -1;
    }

    init_plans();

    return 0;
}


static int
rt_traverse(PyObject *module, visitproc visit, void *arg)
{
    RtState *state = static_cast<RtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        return 0;
    }

    // Per-code states live on their code objects' co_extra, not on the module - the code owns them, so the module does
    // not visit them here (and holds no reference to the codes: no leak). Only the compile queue holds code refs.
    if (
        queue_traverse(&state->tier_up_queue, visit, arg) < 0 ||
        queue_traverse(&state->compile_queue, visit, arg) < 0 ||
        queue_traverse(&state->self_tier_up_queue, visit, arg) < 0 ||
        queue_traverse(&state->self_compile_queue, visit, arg) < 0
    ) {
        return -1;
    }

    Py_VISIT(state->code_memory_type);
    Py_VISIT(state->raw_words_type);
    Py_VISIT(state->profile_store_type);
    Py_VISIT(state->monitoring_disable);
    Py_VISIT(state->swap_pending);
    if (traverse_self_swap_pending(state->self_swap_pending, visit, arg) < 0) {
        return -1;
    }
    Py_VISIT(state->sync_callback);

    return 0;
}


static int
rt_clear(PyObject *module)
{
    RtState *state = static_cast<RtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        return 0;
    }

    PyInterpreterState *interp = static_cast<PyInterpreterState *>(_Py_atomic_load_ptr_relaxed(&state->interp));
    uninstall_state_cleanup(state, interp, true);

    Py_CLEAR(state->code_memory_type);
    Py_CLEAR(state->raw_words_type);
    Py_CLEAR(state->profile_store_type);

    return 0;
}


static void
rt_free(void *module)
{
    (void)rt_clear(static_cast<PyObject *>(module));
}


static PyModuleDef_Slot rt_slots[] = {
    {
        .slot = Py_mod_exec,
        .value = reinterpret_cast<void *>(rt_exec),
    },
    {
        .slot = Py_mod_multiple_interpreters,
        .value = Py_MOD_MULTIPLE_INTERPRETERS_SUPPORTED,
    },
    {
        .slot = Py_mod_gil,
        .value = Py_MOD_GIL_NOT_USED,
    },
    {
        .slot = 0,
        .value = nullptr,
    },
};


static PyModuleDef rt_module = {
    .m_base = PyModuleDef_HEAD_INIT,
    .m_name = "paal._rt",
    .m_doc = "Internal native runtime for paal.",
    .m_size = sizeof(RtState),
    .m_methods = nullptr,
    .m_slots = rt_slots,
    .m_traverse = rt_traverse,
    .m_clear = rt_clear,
    .m_free = rt_free,
};


}  // namespace rt


PyMODINIT_FUNC
PyInit__rt(void)
{
    if (rt::ensure_lock() < 0) {
        return nullptr;
    }
    return PyModuleDef_Init(&rt::rt_module);
}
