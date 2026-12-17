// `paal._rt` CPython extension module entry point: session install/uninstall, code-state & compile-queue Python API,
// diagnostics, thin wrappers over watches / noted types / code memory, and module lifecycle slots.
//
// The runtime implementation is organized across sibling translation units in `paal/_rt/` (all compiled into this
// single extension with hidden internal visibility):
//   - codestate.{hh,cc}: co_extra per-code state, runtime lock, fast-entry list, compile/tier-up queues, ST fast head
//   - eval.{hh,cc}:      eval-frame hook, hookless vectorcall & PY_START, monitoring checks, deopt handoff
//   - calls.{hh,cc}:     direct native call dispatch, __call__ probe, fused map ctor, direct gen creation/resume
//   - hir_frames.cc:     HIR spliced-callee lazy frame push/leave/finish, frameless deopt stack, gen/send endings
//   - virtpool.{hh,cc}:  per-thread scratch pool for short-lived virtual dicts and tuples
//   - layout.{hh,cc}:    offsetof/sizeof CPython ABI layout tables, build info, bytecode & code snapshots
//   - plans.{hh,cc}:     compile-time attr/method/slot/getset/store/ctor fast-path planners
//   - watches.{hh,cc}:   dict/type/function watchers, dependency blocks, ABC/SGA caches
//   - noted_types.{hh,cc}: weak-referenced noted-type feedback registry
//   - helpers.{hh,cc}:   runtime helper address table & general call/bind fallbacks
//   - codememory.{hh,cc}: 2 MB huge-page-aligned executable code arena & CodeMemory type

#include "python.hh"

#include <stdint.h>
#include <unistd.h>

#include "arena.hh"
#include "calls.hh"
#include "codememory.hh"
#include "codestate.hh"
#include "eval.hh"
#include "helpers.hh"
#include "layout.hh"
#include "noted_types.hh"
#include "plans.hh"
#include "raii.hh"
#include "rt.hh"
#include "structs.hh"
#include "watches.hh"
#include "words.hh"

#include "internal/pycore_ceval.h"          // _PyEval_EvalFrameDefault
#include "internal/pycore_freelist_state.h" // _Py_freelists
#include "internal/pycore_pystate.h"        // _PyThreadStateImpl
#include "internal/pycore_qsbr.h"           // _qsbr_thread_state, _qsbr_shared


PaalRtState *
paal_rt_get_state(PyObject *module)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        PyErr_SetString(PyExc_RuntimeError, "paal._rt module state is unavailable");
        return nullptr;
    }
    return state;
}


// === Session install / uninstall / mode ===


static PyObject *
paal_rt_install(PyObject *module, PyObject *args, PyObject *kwargs)
{
    PaalRtState *state = paal_rt_get_state(module);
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
        nullptr,
    };
    unsigned long long threshold = 10;
    int call_stats = 0;
    int fresh = 0;
    int hookless = 0;
    PyObject *monitoring_disable = nullptr;
    long long storm_window_ns = PAAL_DEOPT_WINDOW_DEFAULT_NS;
    unsigned long long self_threshold = 200;
    PyObject *self_prefixes_obj = nullptr;
    int self_interleave = 0;
    unsigned long long self_max_bytecode = 4096;
    if (!PyArg_ParseTupleAndKeywords(
        args,
        kwargs,
        "|KpppOLKOiK:install",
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
        &self_max_bytecode
    )) {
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
            (!_Py_atomic_load_int_relaxed(&state->hookless) && current != paal_eval_frame)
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
    paal::PyRef pending;
    if (hookless) {
        pending = paal::PyRef::steal(PySet_New(nullptr));
        if (!pending) {
            return nullptr;
        }
    }

    if (paal_rt_ensure_extra_index() < 0) {
        return nullptr;
    }

    void *parsed_self_prefixes = nullptr;
    if (paal_rt_parse_self_prefixes(self_prefixes_obj, &parsed_self_prefixes) < 0) {
        return nullptr;
    }

    state->previous_eval_frame = current;
    Py_XSETREF(state->monitoring_disable, hookless ? Py_XNewRef(monitoring_disable) : nullptr);
    {
        paal::PyMutexGuard guard(&state->swap_mutex);
        Py_XSETREF(state->swap_pending, pending.release());
    }
    _Py_atomic_store_uintptr_release(&paal_rt_clean_ivers, UINTPTR_MAX);
    _Py_atomic_store_uintptr_release(&paal_rt_monitored_ivers, UINTPTR_MAX);
    _Py_atomic_store_uint64_relaxed(&paal_rt_own_monitors, hookless ? PAAL_OWN_MONITORS : 0);

    uint64_t gen;
    void *old_self_prefixes = nullptr;
    {
        paal::RuntimeLockGuard guard;
        _Py_atomic_store_ptr_relaxed(&state->interp, interp);
        state->threshold = static_cast<uint64_t>(threshold);
        _Py_atomic_store_uint64_relaxed(&state->effective_threshold, state->threshold);
        _Py_atomic_store_uint64_relaxed(&state->self_threshold, static_cast<uint64_t>(self_threshold));
        _Py_atomic_store_uint64_relaxed(&state->self_max_bytecode, static_cast<uint64_t>(self_max_bytecode));
        state->self_interleave = self_interleave;
        state->self_tier_up_streak = 0;
        state->self_user_streak = 0;
        old_self_prefixes = paal_rt_swap_self_prefixes_locked(state, parsed_self_prefixes);
        _Py_atomic_store_int64_relaxed(&state->storm_window_ns, static_cast<int64_t>(storm_window_ns));
        _Py_atomic_store_int_relaxed(&state->call_stats, call_stats);
        _Py_atomic_store_int_relaxed(&state->hookless, hookless);
        gen = ++paal_rt_generation_counter;  // a fresh session: prior states are stale and re-count
        _Py_atomic_store_uint64_relaxed(&state->generation, gen);
        if (fresh) {
            state->reuse_from = gen;  // ... and what they compiled is another engine's
        }
        _Py_atomic_store_int_release(&state->installed, 1);
        state->next_active = paal_rt_active_states;
        paal_rt_active_states = state;
    }
    paal_rt_free_self_prefixes(old_self_prefixes);

    // publish for the hook's lock-free path (after every field above is set)
    // (the word generated code compares a code state's generation with before entering its code directly: no
    // generation's in a session that counts every call - a direct entry counts none)
    _Py_atomic_store_uint64_release(&paal_rt_live_generation, call_stats ? 0 : gen);
    _Py_atomic_store_ptr_release(&paal_rt_hot_state, state);
    (void)paal_rt_global_monitors_clean(_PyThreadState_GET());

    if (!hookless) {
        _PyInterpreterState_SetEvalFrameFunc(interp, paal_eval_frame);
    }

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_uninstall(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!_Py_atomic_load_int_acquire(&state->installed)) {
        Py_RETURN_NONE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);
    int was_hookless = _Py_atomic_load_int_relaxed(&state->hookless);

    if (_Py_atomic_load_ptr_relaxed(&state->interp) != interp || (!was_hookless && current != paal_eval_frame)) {
        PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook is not currently installed");
        return nullptr;
    }

    if (_Py_atomic_load_ptr_acquire(&paal_rt_hot_state) == state) {
        _Py_atomic_store_uint64_release(&paal_rt_live_generation, 0);
        _Py_atomic_store_uintptr_release(&paal_rt_clean_ivers, UINTPTR_MAX);
        _Py_atomic_store_uintptr_release(&paal_rt_monitored_ivers, UINTPTR_MAX);
        _Py_atomic_store_ptr_release(&paal_rt_hot_state, nullptr);
        _Py_atomic_store_ssize_relaxed(&paal_st_worker_count, 0);
        _Py_atomic_store_uintptr_release(&paal_st_expected_head, 0);
        _Py_atomic_store_uintptr_release(&paal_st_head, 0);
    }

    if (!was_hookless) {
        _PyInterpreterState_SetEvalFrameFunc(
            interp,
            state->previous_eval_frame != nullptr ? state->previous_eval_frame : _PyEval_EvalFrameDefault
        );
    }
    else {
        // (the functions given the entry keep it: with no session installed it runs them in the interpreter)
        _Py_atomic_store_uint64_relaxed(&paal_rt_own_monitors, 0);
        {
            paal::PyMutexGuard guard(&state->swap_mutex);
            Py_CLEAR(state->swap_pending);
        }
        Py_CLEAR(state->monitoring_disable);
        _Py_atomic_store_int_relaxed(&state->hookless, 0);
    }

    PaalCodeQueue detached[4];
    void *old_self_prefixes = nullptr;
    {
        paal::RuntimeLockGuard guard;
        _Py_atomic_store_int_release(&state->installed, 0);
        _Py_atomic_store_ptr_relaxed(&state->interp, nullptr);
        old_self_prefixes = paal_rt_swap_self_prefixes_locked(state, nullptr);
        paal_fast_list_clear_all();
        PaalRtState **link = &paal_rt_active_states;
        while (*link != nullptr) {
            if (*link == state) {
                *link = (*link)->next_active;
                break;
            }
            link = &(*link)->next_active;
        }
        state->next_active = nullptr;
        paal_rt_detach_compile_queues(state, detached);
        // States (including any left QUEUED with the now-released queue) are no longer enumerable - they live on their
        // code objects' co_extra. A future re-install bumps the generation, so each resets to COUNTING on next access.
    }
    paal_rt_free_self_prefixes(old_self_prefixes);
    paal_rt_release_detached_queues(detached);
    paal_noted_types_settle();  // (docs/63: no compile thread is left to; the registry must not keep a type)

    state->previous_eval_frame = nullptr;

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_is_installed(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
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
        _PyInterpreterState_GetEvalFrameFunc(interp) == paal_eval_frame
    ) {
        Py_RETURN_TRUE;
    }
    Py_RETURN_FALSE;
}


// How frames reach compiled code in the installed session (docs/74): 'hook' (the eval-frame hook), 'vectorcall' (no
// hook: each function's own entry), or None with nothing installed.
static PyObject *
paal_rt_entry_mode(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!_Py_atomic_load_int_acquire(&state->installed)) {
        Py_RETURN_NONE;
    }
    PyInterpreterState *interp = static_cast<PyInterpreterState *>(_Py_atomic_load_ptr_relaxed(&state->interp));
    if (interp != nullptr && _PyInterpreterState_GetEvalFrameFunc(interp) == paal_eval_frame) {
        return PyUnicode_FromString("hook");
    }
    return PyUnicode_FromString(_Py_atomic_load_int_relaxed(&state->hookless) ? "vectorcall" : "none");
}


static PyObject *
paal_rt_has_vectorcall_entry(PyObject *Py_UNUSED(module), PyObject *func)
{
    if (!PyFunction_Check(func)) {
        PyErr_SetString(PyExc_TypeError, "expected a function");
        return nullptr;
    }
    return PyBool_FromLong(reinterpret_cast<PyFunctionObject *>(func)->vectorcall == paal_vectorcall_entry);
}


static PyObject *
paal_rt_set_thread_disabled(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    int disabled = PyObject_IsTrue(arg);
    if (disabled < 0) {
        return nullptr;
    }
    paal_rt_tls_disabled = disabled != 0;
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_is_thread_disabled(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return PyBool_FromLong(paal_rt_tls_disabled ? 1 : 0);
}


static PyObject *
paal_rt_set_thread_self_accel(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    int enabled = PyObject_IsTrue(arg);
    if (enabled < 0) {
        return nullptr;
    }
    paal_rt_tls_self = enabled != 0;
    Py_RETURN_NONE;
}


// === Diagnostics (LOAD_ATTR generic-path misses, docs/50) ===


// LOAD_ATTR sites that took the generic path, {(code, offset): count}. Counted by the generic getattr helper when
// asked (one relaxed load otherwise); the dict is touched inside its critical section, which a collection or a
// finalizer running under it may suspend and resume - a plain mutex here could deadlock on a finalizer's own miss.
int paal_rt_diag_attr_misses = 0;
static PyObject *paal_rt_attr_miss_counts = nullptr;

static PyObject *
paal_rt_attr_miss_dict()
{
    PyObject *counts = static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_rt_attr_miss_counts));
    if (counts == nullptr) {
        PyObject *made = PyDict_New();
        if (made == nullptr) {
            return nullptr;
        }
        PyObject *expected = nullptr;
        if (_Py_atomic_compare_exchange_ptr(&paal_rt_attr_miss_counts, &expected, made)) {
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
paal_rt_count_attr_miss(PyCodeObject *code, Py_ssize_t offset)
{
    PyObject *exc = PyErr_GetRaisedException();  // (called after a failed getattr too)
    PyObject *counts = paal_rt_attr_miss_dict();
    if (counts != nullptr) {
        paal::PyRef key = paal::PyRef::steal(Py_BuildValue("(On)", code, offset));
        if (key) {
            Py_BEGIN_CRITICAL_SECTION(counts);
            PyObject *cur = PyDict_GetItemWithError(counts, key.get());  // borrowed
            long long n = cur != nullptr ? PyLong_AsLongLong(cur) : 0;
            paal::PyRef val = paal::PyRef::steal(PyLong_FromLongLong(n + 1));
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
paal_rt_set_diagnostics(PyObject *Py_UNUSED(module), PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("attr_misses"),
        nullptr,
    };
    int attr_misses = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|p:set_diagnostics", kwlist, &attr_misses)) {
        return nullptr;
    }
    _Py_atomic_store_int_relaxed(&paal_rt_diag_attr_misses, attr_misses);
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_get_attr_misses(PyObject *Py_UNUSED(module), PyObject *args)
{
    int reset = 0;
    if (!PyArg_ParseTuple(args, "|p:get_attr_misses", &reset)) {
        return nullptr;
    }
    PyObject *counts = static_cast<PyObject *>(_Py_atomic_load_ptr(&paal_rt_attr_miss_counts));
    if (counts == nullptr) {
        return PyDict_New();
    }
    PyObject *copy = PyDict_Copy(counts);
    if (copy != nullptr && reset) {
        PyDict_Clear(counts);
    }
    return copy;
}


// === Code-state, compile-queue & native-code attachment API ===


static PyObject *
paal_rt_get_code_state(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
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
    uint64_t deopts = 0;
    PaalCodeStatus status = PAAL_CODE_COUNTING;
    uintptr_t entry_addr = 0;
    int has_direct = 0;
    paal::PyRef failure_reason;
    Py_ssize_t retired = 0;
    uint32_t site_off[PAAL_DEOPT_SITES];
    uint32_t site_n[PAAL_DEOPT_SITES];

    {
        paal::RuntimeLockGuard guard;
        PaalCodeState *code_state = paal_rt_find_code_state(state, code);
        counter = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->counter) : 0;
        native_calls = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) : 0;
        deopts = code_state != nullptr ? _Py_atomic_load_uint64_relaxed(&code_state->deopts) : 0;
        status = code_state != nullptr
            ? static_cast<PaalCodeStatus>(paal_cs_status(code_state)) : PAAL_CODE_COUNTING;
        entry_addr = code_state != nullptr
            ? reinterpret_cast<uintptr_t>(_Py_atomic_load_ptr_acquire(&code_state->entry)) : 0;
        has_direct = code_state != nullptr && _Py_atomic_load_ptr_relaxed(&code_state->direct) != nullptr;
        failure_reason = paal::PyRef::borrow(
            code_state != nullptr && code_state->failure_reason != nullptr ? code_state->failure_reason : Py_None);
        // superseded compiles kept until the code object dies (a frame may still run them; docs/49)
        retired = code_state != nullptr ? code_state->retired_metadata_len : 0;
        for (int i = 0; i < PAAL_DEOPT_SITES; i++) {
            site_off[i] = code_state != nullptr
                ? _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_off[i]) : UINT32_MAX;
            site_n[i] = code_state != nullptr ? _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_n[i]) : 0;
        }
    }

    paal::PyRef sites = paal::PyRef::steal(PyDict_New());  // {bytecode offset: deopts there} (docs/53)
    if (!sites) {
        return nullptr;
    }
    for (int i = 0; i < PAAL_DEOPT_SITES; i++) {
        if (site_off[i] == UINT32_MAX) {
            continue;
        }
        paal::PyRef k = paal::PyRef::steal(PyLong_FromUnsignedLong(site_off[i]));
        paal::PyRef v = paal::PyRef::steal(PyLong_FromUnsignedLong(site_n[i]));
        if (!k || !v || PyDict_SetItem(sites.get(), k.get(), v.get()) < 0) {
            return nullptr;
        }
    }
    return Py_BuildValue(
        "{s:K,s:K,s:K,s:K,s:O,s:O,s:s,s:O,s:n,s:O}",
        "counter", static_cast<unsigned long long>(counter),
        "native_calls", static_cast<unsigned long long>(native_calls),
        "deopts", static_cast<unsigned long long>(deopts),
        "entry", static_cast<unsigned long long>(entry_addr),
        "direct", has_direct ? Py_True : Py_False,
        "disabled", status == PAAL_CODE_DISABLED ? Py_True : Py_False,
        "state", paal_rt_code_status_name(status),
        "failure_reason", failure_reason.get(),
        "retired", retired,
        "deopt_sites", sites.get()
    );
}


// The address of a code object's PaalCodeState, creating it when the code has none yet (docs/54): the state hangs
// off the code's co_extra and lives as long as the code, which the plan that bakes the address pins.
static PyObject *
paal_rt_code_state_addr(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PaalCodeState *code_state = nullptr;
    {
        paal::RuntimeLockGuard guard;
        code_state = paal_rt_get_or_create_code_state(state, reinterpret_cast<PyCodeObject *>(arg));
    }
    if (code_state == nullptr) {
        return nullptr;
    }
    return PyLong_FromUnsignedLongLong(reinterpret_cast<uintptr_t>(code_state));
}


// A code's direct entry (docs/80), as the engine that made it says: the address of generated code a compiled caller
// calls with the call's window (see PaalCodeState.direct), or 0 to take it away. Only for a code that is READY.
static PyObject *
paal_rt_set_direct_entry(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    if (!PyArg_ParseTuple(args, "O!K:set_direct_entry", &PyCode_Type, &code_obj, &addr)) {
        return nullptr;
    }
    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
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
        paal_cs_refresh_fast(code_state);
    }
    Py_RETURN_TRUE;
}


static PyObject *
paal_rt_set_frameless_entry(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    if (!PyArg_ParseTuple(args, "O!K:set_frameless_entry", &PyCode_Type, &code_obj, &addr)) {
        return nullptr;
    }
    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        Py_RETURN_FALSE;
    }
    void *ptr = reinterpret_cast<void *>(static_cast<uintptr_t>(addr));
    if (_Py_atomic_load_ptr_acquire(&code_state->entry) == nullptr &&
            _Py_atomic_load_ptr_acquire(&code_state->saved_entry) != nullptr) {
        code_state->saved_frameless = ptr;
    }
    else {
        _Py_atomic_store_ptr_release(&code_state->frameless, ptr);
        paal_cs_refresh_fast(code_state);
    }
    Py_RETURN_TRUE;
}


// Quick lock-free probe of a pinned PaalCodeState's frameless readiness:
//  1: has a live fast_frameless_entry
// -1: already compiled at optimizing tier (READY, tier_up_at == 0) without a frameless entry
//  0: not yet settled (counting, queued, or first-tier)
static PyObject *
paal_rt_state_frameless_status(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    if (addr == 0) {
        return PyLong_FromLong(0);
    }
    PaalCodeState *cs = reinterpret_cast<PaalCodeState *>(static_cast<uintptr_t>(addr));
    if (_Py_atomic_load_ptr_acquire(&cs->fast_frameless_entry) != nullptr) {
        return PyLong_FromLong(1);
    }
    int status = _Py_atomic_load_int_acquire(&cs->status);
    uint64_t tier_up_at = _Py_atomic_load_uint64_relaxed(&cs->tier_up_at);
    if (status == PAAL_CODE_READY && tier_up_at == 0 && _Py_atomic_load_ptr_acquire(&cs->entry) != nullptr) {
        return PyLong_FromLong(-1);
    }
    return PyLong_FromLong(0);
}


static PyObject *
paal_rt_set_unboxed_entry(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long addr = 0;
    unsigned long long sig = 0;
    if (!PyArg_ParseTuple(args, "O!KK:set_unboxed_entry", &PyCode_Type, &code_obj, &addr, &sig)) {
        return nullptr;
    }
    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_find_code_state(state, reinterpret_cast<PyCodeObject *>(code_obj));
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        Py_RETURN_FALSE;
    }
    PaalUnboxedTarget *tgt = nullptr;
    if (addr != 0 && sig != 0) {
        if (code_state->retired_unboxed_targets_len == code_state->retired_unboxed_targets_cap) {
            Py_ssize_t new_cap =
                code_state->retired_unboxed_targets_cap ? code_state->retired_unboxed_targets_cap * 2 : 4;
            PaalUnboxedTarget **grown = static_cast<PaalUnboxedTarget **>(PyMem_RawRealloc(
                code_state->retired_unboxed_targets,
                static_cast<size_t>(new_cap) * sizeof(PaalUnboxedTarget *)
            ));
            if (grown == nullptr) {
                return PyErr_NoMemory();
            }
            code_state->retired_unboxed_targets = grown;
            code_state->retired_unboxed_targets_cap = new_cap;
        }
        tgt = static_cast<PaalUnboxedTarget *>(PyMem_RawMalloc(sizeof(*tgt)));
        if (tgt == nullptr) {
            return PyErr_NoMemory();
        }
        tgt->entry = reinterpret_cast<void *>(static_cast<uintptr_t>(addr));
        tgt->sig = static_cast<uint64_t>(sig);
        code_state->retired_unboxed_targets[code_state->retired_unboxed_targets_len++] = tgt;
    }
    if (_Py_atomic_load_ptr_acquire(&code_state->entry) == nullptr &&
            _Py_atomic_load_ptr_acquire(&code_state->saved_entry) != nullptr) {
        code_state->saved_unboxed_target = tgt;
    }
    else {
        _Py_atomic_store_ptr_release(&code_state->unboxed_target, tgt);
        paal_cs_refresh_fast(code_state);
    }
    Py_RETURN_TRUE;
}


// Quick lock-free probe of a pinned PaalCodeState's typed unboxed-int frameless readiness:
// >0: live signature `sig` of `fast_unboxed_target`
// -1: already compiled at optimizing tier (READY, tier_up_at == 0) without an unboxed entry
//  0: not yet settled (counting, queued, or first-tier)
static PyObject *
paal_rt_state_unboxed_sig(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    if (addr == 0) {
        return PyLong_FromLong(0);
    }
    PaalCodeState *cs = reinterpret_cast<PaalCodeState *>(static_cast<uintptr_t>(addr));
    PaalUnboxedTarget *ub =
        static_cast<PaalUnboxedTarget *>(_Py_atomic_load_ptr_acquire(&cs->fast_unboxed_target));
    if (ub != nullptr) {
        return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(ub->sig));
    }
    int status = _Py_atomic_load_int_acquire(&cs->status);
    uint64_t tier_up_at = _Py_atomic_load_uint64_relaxed(&cs->tier_up_at);
    if (status == PAAL_CODE_READY && tier_up_at == 0 && _Py_atomic_load_ptr_acquire(&cs->entry) != nullptr) {
        return PyLong_FromLong(-1);
    }
    return PyLong_FromLong(0);
}


// What a direct entry (docs/80) is made from, of one code object: its frame's size, how many locals, how many
// arguments, where its bytecode is and where the words are that the entry reads each time - all fixed for the code's
// life - and the generation of the session that asks. `deferred`: a reference to the code needs no count.
static PyObject *
paal_rt_direct_entry_facts(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    PaalCodeState *code_state = nullptr;
    {
        paal::RuntimeLockGuard guard;
        code_state = paal_rt_get_or_create_code_state(state, code);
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


static PyObject *
paal_rt_disable_code(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        return nullptr;
    }
    paal_cs_set_status(code_state, PAAL_CODE_DISABLED);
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
    _Py_atomic_store_ptr_release(&code_state->entry, nullptr);
    paal_cs_refresh_fast(code_state);
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_enqueue_compile_request(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        return nullptr;
    }
    if (!paal_cs_claim_status(code_state, PAAL_CODE_COUNTING, PAAL_CODE_QUEUED)) {
        Py_RETURN_FALSE;
    }
    if (paal_rt_enqueue_code_locked(state, nullptr, code, false, nullptr) < 0) {
        return nullptr;
    }
    Py_RETURN_TRUE;
}


// The number of code objects waiting in the compile queues (user + self) (observability: waiting for JIT to go idle).
static PyObject *
paal_rt_get_compile_queue_length(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    Py_ssize_t n = 0;
    {
        paal::RuntimeLockGuard guard;
        n = (
            state->compile_queue.len +
            state->tier_up_queue.len +
            state->self_compile_queue.len +
            state->self_tier_up_queue.len
        );
    }
    return PyLong_FromSsize_t(n);
}


static PyObject *
paal_rt_get_queue_stats(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    Py_ssize_t uc = 0;
    Py_ssize_t ut = 0;
    Py_ssize_t sc = 0;
    Py_ssize_t st = 0;
    {
        paal::RuntimeLockGuard guard;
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


// A tier-up asked for from outside the hook (docs/50): the runtime re-queues an optimized caller when a callee its
// plans waited on has compiled. Only a READY code; any armed natural tier-up is disarmed, this one standing in for it.
static PyObject *
paal_rt_request_tier_up(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        Py_RETURN_FALSE;
    }
    _Py_atomic_store_uint64_relaxed(&code_state->tier_up_at, 0);
    paal_cs_refresh_fast(code_state);
    bool is_self = (_Py_atomic_load_uint8_relaxed(&code_state->self_code) == 1);
    if (paal_rt_enqueue_code_locked(state, code_state, code, true, nullptr, true, is_self) < 0) {
        return nullptr;
    }
    Py_RETURN_TRUE;
}


// Arm (or, with 0, disarm) a READY code's recompile request without attaching anything: it is queued once the code
// has been entered natively `threshold` more times. For an engine that looked at a code again and found nothing to
// recompile it for yet (paal.engines) - attach_code arms the same counter for one it does recompile.
static PyObject *
paal_rt_arm_tier_up(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    PyObject *code_obj = nullptr;
    unsigned long long threshold = 0;
    if (!PyArg_ParseTuple(args, "O!K:arm_tier_up", &PyCode_Type, &code_obj, &threshold)) {
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);
    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state == nullptr || !state->installed || paal_cs_status(code_state) != PAAL_CODE_READY) {
        Py_RETURN_FALSE;
    }
    _Py_atomic_store_uint64_relaxed(
        &code_state->tier_up_at,
        threshold ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + threshold : 0
    );
    paal_cs_refresh_fast(code_state);
    Py_RETURN_TRUE;
}


static PyObject *
paal_rt_take_compile_request(PyObject *module, PyObject *args, PyObject *kwargs)
{
    PaalRtState *state = paal_rt_get_state(module);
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

    PaalCompileRequest request;
    {
        paal::RuntimeLockGuard guard;
        request = paal_rt_take_compile_request_locked(state);
    }
    paal_rt_origin_clear(&request.origin);

    if (request.code == nullptr) {
        Py_RETURN_NONE;
    }
    return reinterpret_cast<PyObject *>(request.code);
}


// The next request with where it came from (docs/63): (code, function_ref, globals_addr, builtins_addr) - a weak
// reference to the function of the frame it was made for, and the addresses of that frame's globals and builtins;
// None, 0, 0 for a request made from outside the hook - or None with nothing queued. Everything that can fail is made
// before the request is taken: a request is never lost to a failed allocation.
static PyObject *
paal_rt_take_compile_request_with_origin(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    paal::PyRef result = paal::PyRef::steal(PyTuple_New(4));
    if (!result) {
        return nullptr;
    }

    PaalCompileRequest request;
    {
        paal::RuntimeLockGuard guard;
        request = paal_rt_take_compile_request_locked(state);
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
        paal_rt_origin_clear(&request.origin);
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


static PyObject *
paal_rt_take_compile_request_for_worker(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    paal::PyRef result = paal::PyRef::steal(PyTuple_New(5));
    if (!result) {
        return nullptr;
    }

    bool was_tier_up = false;
    PaalCompileRequest request;
    {
        paal::RuntimeLockGuard guard;
        request = paal_rt_take_compile_request_locked(state, true, &was_tier_up);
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
        paal_rt_origin_clear(&request.origin);
    }
    PyObject *items[5] = {
        reinterpret_cast<PyObject *>(request.code),
        request.origin.function_ref,
        globals_addr != nullptr ? globals_addr : PyLong_FromLong(0),
        builtins_addr != nullptr ? builtins_addr : PyLong_FromLong(0),
        Py_NewRef(was_tier_up ? Py_True : Py_False),
    };
    for (Py_ssize_t i = 0; i < 5; i++) {
        PyTuple_SET_ITEM(result.get(), i, items[i] != nullptr ? items[i] : Py_NewRef(Py_None));
    }
    return result.release();
}


// Release the in-flight tier-up lock for a code object once a worker finishes serving it; if an explicit tier-up
// request arrived while it was compiling (PAAL_TIER_UP_REQUEUE), re-enqueue it atomically.
static PyObject *
paal_rt_finish_compile_request(PyObject *module, PyObject *arg)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }
    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);
    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state != nullptr) {
        int cur_q = _Py_atomic_load_int_acquire(&code_state->tier_up_queued);
        if (cur_q == PAAL_TIER_UP_REQUEUE &&
                state->installed && paal_cs_status(code_state) == PAAL_CODE_READY) {
            _Py_atomic_store_int_release(&code_state->tier_up_queued, PAAL_TIER_UP_IDLE);
            bool is_self = (_Py_atomic_load_uint8_relaxed(&code_state->self_code) == 1);
            if (paal_rt_enqueue_code_locked(state, code_state, code, true, nullptr, false, is_self) < 0) {
                PyErr_Clear();
                paal_cs_restore_detached_locked(code_state);
            }
        }
        else if (cur_q >= PAAL_TIER_UP_IN_FLIGHT) {
            _Py_atomic_store_int_release(&code_state->tier_up_queued, PAAL_TIER_UP_IDLE);
            paal_cs_restore_detached_locked(code_state);
        }
    }
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_mark_failed(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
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

    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        return nullptr;
    }

    Py_INCREF(reason);
    Py_XSETREF(code_state->failure_reason, reason);
    paal_cs_set_status(code_state, PAAL_CODE_FAILED);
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
    _Py_atomic_store_ptr_release(&code_state->entry, nullptr);
    paal_cs_refresh_fast(code_state);
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_attach_code(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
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
    if (!PyArg_ParseTuple(
        args,
        "OOK|OKpK:attach_code",
        &code_obj,
        &mem_obj,
        &entry_offset,
        &metadata,
        &tier_up_threshold,
        &run_under_monitoring,
        &dep_valid_addr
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

    PaalCodeMemory *mem = reinterpret_cast<PaalCodeMemory *>(mem_obj);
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

    paal::RuntimeLockGuard guard;
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        return nullptr;
    }
    if (code_state->code_mem != nullptr) {
        // A re-attach (tier-up, or the bounded re-tier - docs/33 - so this can happen more than once). Retire the old
        // code + metadata rather than freeing them: a concurrent call on another thread may still be executing the old
        // native code (and writing to the feedback buffer its metadata holds). Every superseded generation is chained
        // in raw C retirement arrays (zero GC-tracked PyList allocations on the JIT thread), retained until the code
        // object dies, when no frame can be running any of them.
        if (code_state->retired_code_mem_len == code_state->retired_code_mem_cap) {
            Py_ssize_t new_cap = code_state->retired_code_mem_cap ? code_state->retired_code_mem_cap * 2 : 4;
            PyObject **grown = static_cast<PyObject **>(
                PyMem_RawRealloc(code_state->retired_code_mem, static_cast<size_t>(new_cap) * sizeof(PyObject *)));
            if (grown == nullptr) {
                return PyErr_NoMemory();
            }
            code_state->retired_code_mem = grown;
            code_state->retired_code_mem_cap = new_cap;
        }
        if (code_state->retired_metadata_len == code_state->retired_metadata_cap) {
            Py_ssize_t new_cap = code_state->retired_metadata_cap ? code_state->retired_metadata_cap * 2 : 4;
            PyObject **grown = static_cast<PyObject **>(PyMem_RawRealloc(
                code_state->retired_metadata,
                static_cast<size_t>(new_cap) * sizeof(PyObject *)
            ));
            if (grown == nullptr) {
                return PyErr_NoMemory();
            }
            code_state->retired_metadata = grown;
            code_state->retired_metadata_cap = new_cap;
        }
        // Transfer existing strong references from code_state into the retirement arrays.
        code_state->retired_code_mem[code_state->retired_code_mem_len++] = code_state->code_mem;
        code_state->retired_metadata[code_state->retired_metadata_len++] = code_state->metadata;
        code_state->code_mem = nullptr;
        code_state->metadata = nullptr;
    }

    Py_INCREF(mem_obj);
    Py_INCREF(metadata);
    code_state->code_mem = mem_obj;
    code_state->metadata = metadata;
    Py_CLEAR(code_state->failure_reason);
    // arm tier-up: recompile-with-specialization once native_calls climbs by `tier_up_threshold` from here (0 = never,
    // e.g. the specialized recompile itself, which must not re-tier).
    _Py_atomic_store_uint64_relaxed(
        &code_state->tier_up_at,
        tier_up_threshold ? _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + tier_up_threshold : 0
    );
    _Py_atomic_store_int_relaxed(&code_state->run_under_monitoring, run_under_monitoring);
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
    paal_cs_set_status(code_state, PAAL_CODE_READY);
    paal_cs_refresh_fast(code_state);

    Py_RETURN_NONE;
}


// === Thin Python wrappers for codememory, watches, noted_types, partial & low-level testing ===


static PyObject *
paal_rt_code_arena_stats(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    return paal_code_arena_stats();
}


static PyObject *
paal_rt_global_cells_alloc(PyObject *Py_UNUSED(module), PyObject *arg)
{
    size_t nbytes = PyLong_AsSize_t(arg);
    if (nbytes == static_cast<size_t>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    uintptr_t addr = paal_global_cells_alloc(nbytes);
    if (addr == 0) {
        return PyErr_NoMemory();
    }
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
}


static PyObject *
paal_rt_global_cells_release(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    Py_ssize_t nbytes = 0;
    if (!PyArg_ParseTuple(args, "Kn:global_cells_release", &addr, &nbytes)) {
        return nullptr;
    }
    paal_global_cells_release(static_cast<uintptr_t>(addr), static_cast<size_t>(nbytes));
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_global_watch_available(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    return PyBool_FromLong(paal_global_watch_available());
}


static PyObject *
paal_rt_deps_alloc(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    uintptr_t addr = paal_deps_alloc();
    if (addr == 0) {
        return PyErr_NoMemory();
    }
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
}


static PyObject *
paal_rt_deps_release(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    paal_deps_release(static_cast<uintptr_t>(addr));
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_deps_watch_global(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *globals = nullptr;
    PyObject *builtins = nullptr;
    PyObject *name = nullptr;
    PyObject *expected = nullptr;
    if (!PyArg_ParseTuple(
        args,
        "KOOOO:deps_watch_global",
        &addr,
        &globals,
        &builtins,
        &name,
        &expected
    )) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_watch_global(
        static_cast<uintptr_t>(addr),
        globals,
        builtins,
        name,
        expected
    ));
}


static PyObject *
paal_rt_deps_watch_type(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *cls = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(args, "KOI:deps_watch_type", &addr, &cls, &version)) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_watch_type(static_cast<uintptr_t>(addr), cls, static_cast<uint32_t>(version)));
}


static PyObject *
paal_rt_deps_watch_func(PyObject *Py_UNUSED(module), PyObject *args)
{
    unsigned long long addr = 0;
    PyObject *func = nullptr;
    PyObject *code = nullptr;
    PyObject *defaults = nullptr;
    PyObject *kwdefaults = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(
        args,
        "KOOOOI:deps_watch_func",
        &addr,
        &func,
        &code,
        &defaults,
        &kwdefaults,
        &version
    )) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_watch_func(
        static_cast<uintptr_t>(addr),
        func,
        code,
        defaults,
        kwdefaults,
        static_cast<uint32_t>(version)
    ));
}


static PyObject *
paal_rt_deps_is_valid(PyObject *Py_UNUSED(module), PyObject *arg)
{
    unsigned long long addr = PyLong_AsUnsignedLongLong(arg);
    if (addr == static_cast<unsigned long long>(-1) && PyErr_Occurred()) {
        return nullptr;
    }
    return PyBool_FromLong(paal_deps_is_valid(static_cast<uintptr_t>(addr)));
}


static PyObject *
paal_rt_abc_setup(PyObject *Py_UNUSED(module), PyObject *args)
{
    PyObject *meta = nullptr;
    unsigned int version = 0;
    PyObject *check = nullptr;
    PyObject *abc_module = nullptr;
    PyObject *data_type = nullptr;
    unsigned long long token = 0;
    if (!PyArg_ParseTuple(
        args,
        "O!IOOO!K:abc_setup",
        &PyType_Type,
        &meta,
        &version,
        &check,
        &abc_module,
        &PyType_Type,
        &data_type,
        &token
    )) {
        return nullptr;
    }
    return PyBool_FromLong(paal_abc_setup(
        reinterpret_cast<PyTypeObject *>(meta), version, check, abc_module,
        reinterpret_cast<PyTypeObject *>(data_type), token)
    );
}


static PyObject *
paal_rt_abc_counter_addr(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(paal_abc_counter_addr()));
}


static PyObject *
paal_rt_sga_setup(PyObject *Py_UNUSED(module), PyObject *args)
{
    PyObject *sga_type = nullptr;
    unsigned int version = 0;
    if (!PyArg_ParseTuple(args, "O!I:sga_setup", &PyType_Type, &sga_type, &version)) {
        return nullptr;
    }
    return PyBool_FromLong(paal_sga_setup(reinterpret_cast<PyTypeObject *>(sga_type), version));
}


static PyObject *
paal_rt_sga_origin_layout(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    unsigned int ver = 0;
    Py_ssize_t val_off = 0;
    Py_ssize_t valid_off = 0;
    if (!paal_sga_origin_layout(&ver, &val_off, &valid_off)) {
        Py_RETURN_NONE;
    }
    return Py_BuildValue("(Inn)", ver, val_off, valid_off);
}


static PyObject *
paal_rt_partial_setup(PyObject *Py_UNUSED(module), PyObject *arg)
{
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "partial_setup expects a type");
        return nullptr;
    }
    return PyBool_FromLong(paal_partial_setup(reinterpret_cast<PyTypeObject *>(arg)));
}


// The types the generated code noted as it recorded them (docs/63; noted_types.cc): the live type noted at an address,
// or None - never noted, or gone.
static PyObject *
paal_rt_noted_type(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    void *addr = PyLong_AsVoidPtr(arg);
    if (addr == nullptr && PyErr_Occurred()) {
        return nullptr;
    }
    PyObject *type = paal_noted_type(reinterpret_cast<uintptr_t>(addr));
    if (type == nullptr) {
        Py_RETURN_NONE;
    }
    return type;
}


static PyObject *
paal_rt_note_type(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    if (!PyType_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a type");
        return nullptr;
    }
    paal_feedback_note_type_raw(arg);
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_settle_noted_types(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    paal_noted_types_settle();
    Py_RETURN_NONE;
}


static PyObject *
paal_rt_noted_types_count(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }
    return PyLong_FromSize_t(paal_noted_types_count());
}


static PyObject *
paal_rt_call_u64_func(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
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
    typedef uint64_t (*paal_u64_func_t)();
    paal_u64_func_t func = reinterpret_cast<paal_u64_func_t>(static_cast<uintptr_t>(addr));
    uint64_t result = func();
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(result));
}


// === Module method table, lifecycle slots & init ===


static void
paal_clear_pyobj_freelist(struct _Py_freelist *fl, bool disable)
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
paal_rt_drain_thread_freelists(PyObject *module, PyObject *const *args, Py_ssize_t nargs)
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
        paal_clear_pyobj_freelist(&fls->tuples[i], disable);
    }
    paal_clear_pyobj_freelist(&fls->lists, disable);
    paal_clear_pyobj_freelist(&fls->dicts, disable);
    paal_clear_pyobj_freelist(&fls->list_iters, disable);
    paal_clear_pyobj_freelist(&fls->tuple_iters, disable);
    paal_clear_pyobj_freelist(&fls->slices, disable);
    paal_clear_pyobj_freelist(&fls->contexts, disable);
    paal_clear_pyobj_freelist(&fls->async_gens, disable);
    paal_clear_pyobj_freelist(&fls->async_gen_asends, disable);
    paal_clear_pyobj_freelist(&fls->futureiters, disable);
    paal_clear_pyobj_freelist(&fls->pycfunctionobject, disable);
    paal_clear_pyobj_freelist(&fls->pycmethodobject, disable);
    paal_clear_pyobj_freelist(&fls->pymethodobjects, disable);
    paal_clear_pyobj_freelist(&fls->floats, disable);
    paal_clear_pyobj_freelist(&fls->complexes, disable);
    paal_clear_pyobj_freelist(&fls->ints, disable);
    paal_clear_pyobj_freelist(&fls->ranges, disable);
    paal_clear_pyobj_freelist(&fls->range_iters, disable);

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


static PyMethodDef paal_rt_methods[] = {
    // Layouts & introspection (layout.cc)
    {
        "get_build_info",
         paal_rt_get_build_info,
         METH_NOARGS,
        PyDoc_STR("Return build and platform information for the paal runtime."),
    },
    {
        "get_tsan_addrs",
        paal_rt_get_tsan_addrs,
        METH_NOARGS,
        PyDoc_STR("Return ThreadSanitizer runtime entry-point addresses when built with TSan, else None."),
    },
    {
        "get_asan_addrs",
        paal_rt_get_asan_addrs,
        METH_NOARGS,
        PyDoc_STR("Return AddressSanitizer runtime entry-point addresses when built with ASan, else None."),
    },
    {
        "get_long_layout",
        paal_rt_get_long_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyLongObject memory layout (offsets/constants) for the int-unbox fast path."),
    },
    {
        "get_float_layout",
        paal_rt_get_float_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyFloatObject memory layout for the float-unbox fast path."),
    },
    {
        "get_type_layout",
        paal_rt_get_type_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyTypeObject layout (tp_version_tag offset, managed-dict flag) for the method cache."),
    },
    {
        "get_object_layout",
        paal_rt_get_object_layout,
        METH_NOARGS,
        PyDoc_STR("Return the PyObject refcount / _PyStackRef / frame layout the inlined CPython internals use."),
    },
    {
        "get_ll_layout",
        paal_rt_get_ll_layout,
        METH_NOARGS,
        PyDoc_STR("Return CPython struct offsets, sizes, and slot addresses for pure-Python MIR intrinsics (paal/llpy)."),
    },
    {
        "get_entry_layout",
        paal_rt_get_entry_layout,
        METH_NOARGS,
        PyDoc_STR("The offsets and constants a direct entry reads, from this build's headers (docs/80)."),
    },
    {
        "get_rote_layout",
        paal_rt_get_rote_layout,
        METH_NOARGS,
        PyDoc_STR("Return the layout the rote engine's micro-ops read beyond get_object_layout."),
    },
    {
        "get_code_bytes",
        paal_rt_get_code_bytes,
        METH_O,
        PyDoc_STR("Return deoptimized canonical bytecode bytes for a code object without racing on specialization."),
    },
    {
        "get_bytecode_copies",
         reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_rt_get_bytecode_copies)),
        METH_FASTCALL,
        PyDoc_STR("Return every copy of a code object's bytecode (its own, then each thread's), as bytes."),
    },
    {
        "get_deopt_sentinel",
        paal_rt_get_deopt_sentinel,
        METH_NOARGS,
        PyDoc_STR("Return the address of the deopt-to-interpreter sentinel result."),
    },
    {
        "get_yield_tags",
        paal_rt_get_yield_tags,
        METH_NOARGS,
        PyDoc_STR("Return the bits set in the value a generator's native code yields (docs/61): (yield, yield from)."),
    },
    {
        "get_code_info",
        paal_rt_get_code_info,
        METH_O,
        PyDoc_STR("Return a stable code-object metadata snapshot."),
    },
    {
        "get_frame_stack",
        paal_rt_get_frame_stack,
        METH_O,
        PyDoc_STR("Return the raw stackref bits of a frame's GC-visible slots (a test hook)."),
    },
    {
        "code_arena_stats",
        paal_rt_code_arena_stats,
        METH_NOARGS,
        PyDoc_STR("The code arena's state: {forced, chunks, used_bytes, chunk_bytes, off} (docs/56)."),
    },

    // Session lifecycle, hookless mode & compile queue (rt.cc / eval.cc / codestate.cc)
    {
        "install",
        _PyCFunction_CAST(paal_rt_install),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Install the paal eval-frame hook (or hookless vectorcall session)."),
    },
    {
        "uninstall",
        paal_rt_uninstall,
        METH_NOARGS,
        PyDoc_STR("Uninstall the paal eval-frame hook."),
    },
    {
        "is_installed",
        paal_rt_is_installed,
        METH_NOARGS,
        PyDoc_STR("Return whether paal is installed."),
    },
    {
        "set_thread_disabled",
        paal_rt_set_thread_disabled,
        METH_O,
        PyDoc_STR("Enable or disable paal eval-frame handling for this thread."),
    },
    {
        "is_thread_disabled",
        paal_rt_is_thread_disabled,
        METH_NOARGS,
        PyDoc_STR("Return whether paal eval-frame handling is disabled for this thread."),
    },
    {
        "set_thread_self_accel",
        paal_rt_set_thread_self_accel,
        METH_O,
        PyDoc_STR("Enable or disable live self-acceleration mode for this thread."),
    },
    {
        "entry_mode",
        paal_rt_entry_mode,
        METH_NOARGS,
        PyDoc_STR("How frames reach compiled code: 'hook', 'vectorcall', or None when nothing is installed."),
    },
    {
        "has_vectorcall_entry",
        paal_rt_has_vectorcall_entry,
        METH_O,
        PyDoc_STR("Whether a function has been given paal's vectorcall entry."),
    },
    {
        "hookless_start",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_rt_hookless_start)),
        METH_FASTCALL,
        PyDoc_STR("sys.monitoring's PY_START callback for a session installed with no eval-frame hook."),
    },
    {
        "swap_vectorcalls",
        paal_rt_swap_vectorcalls,
        METH_NOARGS,
        PyDoc_STR("Give every function put down by hookless_start the vectorcall entry, in one stop-the-world."),
    },
    {
        "pending_swaps",
        paal_rt_pending_swaps,
        METH_NOARGS,
        PyDoc_STR("How many functions are waiting for swap_vectorcalls."),
    },
    {
        "get_code_state",
        paal_rt_get_code_state,
        METH_O,
        PyDoc_STR("Return paal runtime state for a code object."),
    },
    {
        "code_state_addr",
        paal_rt_code_state_addr,
        METH_O,
        PyDoc_STR("The address of a code object's runtime state (created if need be): a known call's pin (docs/54)."),
    },
    {
        "disable_code",
        paal_rt_disable_code,
        METH_O,
        PyDoc_STR("Disable paal runtime handling for a code object."),
    },
    {
        "enqueue_compile_request",
        paal_rt_enqueue_compile_request,
        METH_O,
        PyDoc_STR("Queue a code object for compilation."),
    },
    {
        "get_compile_queue_length",
        paal_rt_get_compile_queue_length,
        METH_NOARGS,
        PyDoc_STR("The number of code objects waiting in the compile queue."),
    },
    {
        "get_queue_stats",
        paal_rt_get_queue_stats,
        METH_NOARGS,
        PyDoc_STR("Return per-queue lengths for user and self-accel compile/tier-up queues."),
    },
    {
        "request_tier_up",
        paal_rt_request_tier_up,
        METH_O,
        PyDoc_STR("Queue an optimizing recompile of a READY code."),
    },
    {
        "arm_tier_up",
        paal_rt_arm_tier_up,
        METH_VARARGS,
        PyDoc_STR("Arm a READY code's recompile request for `threshold` native entries from now (0: disarm)."),
    },
    {
        "take_compile_request",
        _PyCFunction_CAST(paal_rt_take_compile_request),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Take one queued code object for compilation, or None."),
    },
    {
        "take_compile_request_with_origin",
        paal_rt_take_compile_request_with_origin,
        METH_NOARGS,
        nullptr,
    },
    {
        "take_compile_request_for_worker",
        paal_rt_take_compile_request_for_worker,
        METH_NOARGS,
        nullptr,
    },
    {
        "finish_compile_request",
        paal_rt_finish_compile_request,
        METH_O,
        nullptr,
    },
    {
        "mark_failed",
        paal_rt_mark_failed,
        METH_VARARGS,
        PyDoc_STR("Mark a code object as failed."),
    },
    {
        "attach_code",
        paal_rt_attach_code,
        METH_VARARGS,
        PyDoc_STR("Attach executable native code to a code object."),
    },
    {
        "set_direct_entry",
        paal_rt_set_direct_entry,
        METH_VARARGS,
        PyDoc_STR("Give a READY code its direct entry, by address (0 takes it away): docs/80."),
    },
    {
        "set_frameless_entry",
        paal_rt_set_frameless_entry,
        METH_VARARGS,
        PyDoc_STR("Give a READY code its frameless register-passing entry, by address (0 takes it away)."),
    },
    {
        "state_frameless_status",
        paal_rt_state_frameless_status,
        METH_O,
        PyDoc_STR("Probe a pinned code state's frameless status: 1=ready, -1=opt-without-frameless, 0=unsettled."),
    },
    {
        "set_unboxed_entry",
        paal_rt_set_unboxed_entry,
        METH_VARARGS,
        PyDoc_STR("Give a READY code its typed unboxed-int frameless entry & signature (0 takes it away)."),
    },
    {
        "state_unboxed_sig",
        paal_rt_state_unboxed_sig,
        METH_O,
        PyDoc_STR("Probe a pinned code state's typed unboxed-int frameless signature: >0=sig, -1=opt-without, 0=unsettled."),
    },
    {
        "direct_entry_facts",
        paal_rt_direct_entry_facts,
        METH_O,
        PyDoc_STR("What a code's direct entry is made from: sizes, addresses, the session's generation (docs/80)."),
    },

    // Diagnostics, watchers, ABC/SGA/partial setup, ST head & noted types
    {
        "set_diagnostics",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)()>(paal_rt_set_diagnostics)),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Turn the diagnostics counters on or off (attr_misses=bool)."),
    },
    {
        "get_attr_misses",
        paal_rt_get_attr_misses,
        METH_VARARGS,
        PyDoc_STR("The counted LOAD_ATTR generic-path sites: {(code, offset): count}; get_attr_misses(True) resets."),
    },
    {
        "abc_setup",
        paal_rt_abc_setup,
        METH_VARARGS,
        PyDoc_STR("Pin abc.ABCMeta, _abc._abc_instancecheck and the _abc module for isinstance against ABCs (docs/60)."),
    },
    {
        "abc_counter_addr",
        paal_rt_abc_counter_addr,
        METH_NOARGS,
        PyDoc_STR("Address of _abcmodule_state.abc_invalidation_counter (0 if ABC setup has not succeeded)."),
    },
    {
        "sga_setup",
        paal_rt_sga_setup,
        METH_VARARGS,
        PyDoc_STR("Pin typing._SpecialGenericAlias at its unmodified version for fast isinstance/issubclass."),
    },
    {
        "sga_origin_layout",
        paal_rt_sga_origin_layout,
        METH_NOARGS,
        PyDoc_STR("Return (version, value_offset, valid_offset) for _SpecialGenericAlias.__origin__, or None."),
    },
    {
        "partial_setup",
        paal_rt_partial_setup,
        METH_O,
        PyDoc_STR("Discover member offsets of functools.partial for fused CallMapCtor fast path."),
    },
    {
        "global_cells_alloc",
        paal_rt_global_cells_alloc,
        METH_O,
        PyDoc_STR("A zeroed block of global cache cells, by size in bytes: its address (docs/55)."),
    },
    {
        "global_cells_release",
        paal_rt_global_cells_release,
        METH_VARARGS,
        PyDoc_STR("Take a cell block out of the watch registry and free it (docs/55)."),
    },
    {
        "global_watch_available",
        paal_rt_global_watch_available,
        METH_NOARGS,
        PyDoc_STR("Can this interpreter watch globals dicts (a dict watcher id to spare, docs/55)?"),
    },
    {
        "deps_alloc",
        paal_rt_deps_alloc,
        METH_NOARGS,
        PyDoc_STR("Allocate a per-compile watcher dependency block; returns the address of its validity word."),
    },
    {
        "deps_release",
        paal_rt_deps_release,
        METH_O,
        PyDoc_STR("Unregister and free a per-compile watcher dependency block."),
    },
    {
        "deps_watch_global",
        paal_rt_deps_watch_global,
        METH_VARARGS,
        PyDoc_STR("Watch (globals, builtins, name) == expected against a dependency block."),
    },
    {
        "deps_watch_type",
        paal_rt_deps_watch_type,
        METH_VARARGS,
        PyDoc_STR("Watch type version against a dependency block."),
    },
    {
        "deps_watch_func",
        paal_rt_deps_watch_func,
        METH_VARARGS,
        PyDoc_STR("Watch function code/defaults/kwdefaults/version against a dependency block."),
    },
    {
        "deps_is_valid",
        paal_rt_deps_is_valid,
        METH_O,
        PyDoc_STR("Whether a dependency block's validity word is still non-zero."),
    },
    {
        "refresh_st_head",
        paal_rt_refresh_st_head,
        METH_O,
        PyDoc_STR("Snapshot interp->threads.head for lock-free single-threaded fast paths when no user threads exist."),
    },
    {
        "set_workers_busy",
        paal_rt_set_workers_busy,
        METH_O,
        PyDoc_STR("Disable/enable single-threaded fast-path head while compile workers are active."),
    },
    {
        "noted_type",
        paal_rt_noted_type,
        METH_O,
        nullptr,
    },
    {
        "note_type",
        paal_rt_note_type,
        METH_O,
        nullptr,
    },
    {
        "settle_noted_types",
        paal_rt_settle_noted_types,
        METH_NOARGS,
        nullptr,
    },
    {
        "noted_types_count",
        paal_rt_noted_types_count,
        METH_NOARGS,
        nullptr,
    },
    {
        "atomic_read_u64",
        paal_rt_atomic_read_u64,
        METH_O,
        PyDoc_STR("Relaxed-atomic 64-bit load from a raw memory address."),
    },
    {
        "atomic_write_u64",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_rt_atomic_write_u64)),
        METH_FASTCALL,
        PyDoc_STR("Relaxed-atomic 64-bit store to a raw memory address."),
    },

    // Compile-time fast-path planners (plans.cc)
    {
        "has_generic_getattr",
        paal_rt_has_generic_getattr,
        METH_O,
        PyDoc_STR("Whether a type's tp_getattro is the generic PyObject_GenericGetAttr."),
    },
    {
        "type_version",
        paal_rt_type_version,
        METH_O,
        PyDoc_STR("A type's version tag, assigned if it had none; 0 when none can be."),
    },
    {
        "type_keys_overflowed",
        paal_rt_type_keys_overflowed,
        METH_O,
        PyDoc_STR("Whether a heap type's inline split keys have hit SHARED_KEYS_MAX_SIZE."),
    },
    {
        "type_inline_keys",
        paal_rt_type_inline_keys,
        METH_O,
        PyDoc_STR("Ordered tuple of attribute names in a heap type's inline split shared keys, or None."),
    },
    {
        "code_version",
        paal_rt_code_version,
        METH_O,
        PyDoc_STR("The function version MAKE_FUNCTION gives functions of this code object, or 0."),
    },
    {
        "plan_instance_attr",
        paal_rt_plan_instance_attr,
        METH_VARARGS,
        PyDoc_STR("Plan an instance-value attribute cache: (version, value_offset, valid_offset, ...) or None."),
    },
    {
        "plan_class_attr",
        paal_rt_plan_class_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a class receiver's attribute read: (version, meta_version, value, value_type_version) or None."),
    },
    {
        "plan_class_value",
        paal_rt_plan_class_value,
        METH_VARARGS,
        PyDoc_STR("Plan a class attribute read through an instance: (type_version, keys_version, valid_offset, value[, v]) or None."),
    },
    {
        "plan_instance_method",
        paal_rt_plan_instance_method,
        METH_VARARGS,
        PyDoc_STR("Plan an ordinary-class method cache: (func, type_version, keys_version, valid_offset[, is_cm]) or None."),
    },
    {
        "plan_slot_attr",
        paal_rt_plan_slot_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a LOAD_ATTR_SLOT cache for type.name: (version, offset) or None."),
    },
    {
        "plan_member_attr",
        paal_rt_plan_member_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a primitive C PyMemberDef read for type.name: (version, offset, kind) or None."),
    },
    {
        "plan_getset_attr",
        paal_rt_plan_getset_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a C getset_descriptor read for type.name: (version, getter_addr, closure_addr) or None."),
    },
    {
        "plan_tuple_field",
        paal_rt_plan_tuple_field,
        METH_VARARGS,
        PyDoc_STR("Plan a NamedTuple field read for type.name: (version, index) or None."),
    },
    {
        "plan_own_value",
        paal_rt_plan_own_value,
        METH_VARARGS,
        PyDoc_STR("Plan `obj.__dict__[name]` for instances of a type: (version, value_offset, valid_offset) or None."),
    },
    {
        "plan_store_attr",
        paal_rt_plan_store_attr,
        METH_VARARGS,
        PyDoc_STR("Plan a STORE_ATTR cache for type.name: (kind, version, offset) or None."),
    },
    {
        "plan_field_store",
        paal_rt_plan_field_store,
        METH_VARARGS,
        PyDoc_STR("Plan a dataclass field's store into a fresh instance: (kind, version, offset) or None."),
    },
    {
        "plan_member_store",
        paal_rt_plan_member_store,
        METH_VARARGS,
        PyDoc_STR("Plan a primitive C PyMemberDef write for type.name: (version, offset, kind) or None."),
    },
    {
        "plan_ctor_alloc",
        paal_rt_plan_ctor_alloc,
        METH_O,
        PyDoc_STR("Can a constructor splice allocate this class (docs/54)?"),
    },
    {
        "plan_list_subclass_alloc",
        paal_rt_plan_list_subclass_alloc,
        METH_O,
        PyDoc_STR("Can a 0-arg list subclass constructor allocate via AllocInstance?"),
    },
    {
        "immutable_vectorcall",
        paal_rt_immutable_vectorcall,
        METH_O,
        PyDoc_STR("Return tp_vectorcall address for an immutable built-in type, or 0."),
    },

    // Struct type factory (structs.cc)
    {
        "make_struct_type",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_rt_make_struct_type)),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Build a heap struct type with explicit PyMemberDef kinds and optional non-GC allocation."),
    },
    {
        "is_pod_struct_type",
        paal_rt_is_pod_struct_type,
        METH_O,
        PyDoc_STR("True if cls is a non-GC paal struct type with zero object slots, no weakrefs, and no finalizer."),
    },
    {
        "is_arena_struct_type",
        paal_rt_is_arena_struct_type,
        METH_O,
        PyDoc_STR("True if cls is an arena-enabled non-GC paal struct type."),
    },
    {
        "arena_cage_stats",
        paal_rt_arena_cage_stats,
        METH_NOARGS,
        PyDoc_STR("Return global and per-thread mmap VA Arena Cage statistics."),
    },
    {
        "arena_reclaim",
        paal_rt_arena_reclaim,
        METH_NOARGS,
        PyDoc_STR("Poll QSBR quarantine and release unused TLS arena slabs back to the OS via madvise."),
    },
    {
        "arena_clear_list",
        paal_rt_arena_clear_list,
        METH_O,
        PyDoc_STR("Clear a list, batching slab and type decrefs for sole-ref arena-caged POD/no_gc structs."),
    },

    // Helpers & low-level testing (helpers.cc / rt.cc)
    {
        "get_helper_addrs",
        paal_rt_get_helper_addrs,
        METH_NOARGS,
        PyDoc_STR("Return runtime helper addresses for generated code."),
    },
    {
        "call_u64_func",
        paal_rt_call_u64_func,
        METH_O,
        PyDoc_STR("Call a no-argument native function returning uint64_t."),
    },
    {
        "drain_thread_freelists",
        reinterpret_cast<PyCFunction>(reinterpret_cast<void (*)(void)>(paal_rt_drain_thread_freelists)),
        METH_FASTCALL,
        PyDoc_STR("Drain this thread's CPython PyObject freelists (optionally disabling them and awaiting QSBR)."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static int
paal_rt_exec(PyObject *module)
{
    // python.hh pins the headers we build against, but not the interpreter that loads us: the extension's ABI tag
    // (cpython-315t) is shared by every 3.15.x free-threaded release, whose internal layouts may differ. Refuse to load
    // anywhere but the pinned release rather than misread its structs.
    if (Py_Version != PAAL_PY_VERSION_HEX) {
        PyErr_Format(
            PyExc_ImportError,
            "paal._rt is pinned to CPython " PAAL_PY_VERSION " (free-threaded) but is being loaded by %s",
            Py_GetVersion()
        );
        return -1;
    }

    if (paal_rt_find_default_function_vectorcall() < 0) {
        return -1;
    }

    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return -1;
    }

    state->installed = 0;
    _Py_atomic_store_ptr_relaxed(&state->interp, nullptr);
    state->previous_eval_frame = nullptr;
    state->generation = 0;
    state->compile_queue = PaalCodeQueue{};
    state->tier_up_queue = PaalCodeQueue{};
    state->self_compile_queue = PaalCodeQueue{};
    state->self_tier_up_queue = PaalCodeQueue{};
    state->tier_up_streak = 0;
    state->self_tier_up_streak = 0;
    state->self_user_streak = 0;
    state->threshold = 10;
    state->effective_threshold = 10;
    state->self_threshold = 200;
    state->self_max_bytecode = 4096;
    state->self_interleave = 0;
    state->self_prefixes = nullptr;
    state->storm_window_ns = PAAL_DEOPT_WINDOW_DEFAULT_NS;
    state->call_stats = 0;
    state->code_memory_type = nullptr;
    state->raw_words_type = nullptr;
    state->profile_store_type = nullptr;
    state->arena_type = nullptr;
    state->arena_init_str = nullptr;
    state->next_active = nullptr;

    paal_arena_init();
    if (paal_structs_init() < 0) {
        return -1;
    }

    state->code_memory_type = reinterpret_cast<PyTypeObject *>(PyType_FromModuleAndSpec(
        module,
        &paal_code_memory_spec,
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
        &paal_raw_words_spec,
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
        &paal_profile_store_spec,
        nullptr
    ));
    if (state->profile_store_type == nullptr) {
        return -1;
    }

    if (PyModule_AddObjectRef(module, "ProfileStore", reinterpret_cast<PyObject *>(state->profile_store_type)) < 0) {
        return -1;
    }

    state->arena_type = reinterpret_cast<PyTypeObject *>(PyType_FromModuleAndSpec(
        module,
        &paal_arena_spec,
        nullptr
    ));
    if (state->arena_type == nullptr) {
        return -1;
    }

    if (PyModule_AddObjectRef(module, "Arena", reinterpret_cast<PyObject *>(state->arena_type)) < 0) {
        return -1;
    }

    state->arena_init_str = PyUnicode_InternFromString("__init__");
    if (state->arena_init_str == nullptr) {
        return -1;
    }

    return 0;
}


static int
paal_rt_traverse(PyObject *module, visitproc visit, void *arg)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        return 0;
    }

    // Per-code states live on their code objects' co_extra, not on the module - the code owns them, so the module does
    // not visit them here (and holds no reference to the codes: no leak). Only the compile queue holds code refs.
    if (
        paal_rt_queue_traverse(&state->tier_up_queue, visit, arg) < 0 ||
        paal_rt_queue_traverse(&state->compile_queue, visit, arg) < 0 ||
        paal_rt_queue_traverse(&state->self_tier_up_queue, visit, arg) < 0 ||
        paal_rt_queue_traverse(&state->self_compile_queue, visit, arg) < 0
    ) {
        return -1;
    }

    Py_VISIT(state->code_memory_type);
    Py_VISIT(state->raw_words_type);
    Py_VISIT(state->profile_store_type);
    Py_VISIT(state->arena_type);
    Py_VISIT(state->arena_init_str);
    Py_VISIT(state->monitoring_disable);
    Py_VISIT(state->swap_pending);

    return 0;
}


static int
paal_rt_clear(PyObject *module)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        return 0;
    }

    PaalCodeQueue detached[4];
    void *old_self_prefixes = nullptr;
    {
        paal::RuntimeLockGuard guard;
        old_self_prefixes = paal_rt_swap_self_prefixes_locked(state, nullptr);
        paal_rt_detach_compile_queues(state, detached);
        // Per-code states are reaped by the co_extra freefunc when their code objects are collected, not here.
    }
    paal_rt_free_self_prefixes(old_self_prefixes);
    paal_rt_release_detached_queues(detached);
    Py_CLEAR(state->code_memory_type);
    Py_CLEAR(state->raw_words_type);
    Py_CLEAR(state->profile_store_type);
    Py_CLEAR(state->arena_type);
    Py_CLEAR(state->arena_init_str);
    Py_CLEAR(state->monitoring_disable);
    Py_CLEAR(state->swap_pending);

    return 0;
}


static void
paal_rt_free(void *module)
{
    (void)paal_rt_clear(static_cast<PyObject *>(module));
}


static PyModuleDef_Slot paal_rt_slots[] = {
    {
        .slot = Py_mod_exec,
        .value = reinterpret_cast<void *>(paal_rt_exec),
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


static PyModuleDef paal_rt_module = {
    .m_base = PyModuleDef_HEAD_INIT,
    .m_name = "paal._rt",
    .m_doc = "Internal native runtime for paal.",
    .m_size = sizeof(PaalRtState),
    .m_methods = paal_rt_methods,
    .m_slots = paal_rt_slots,
    .m_traverse = paal_rt_traverse,
    .m_clear = paal_rt_clear,
    .m_free = paal_rt_free,
};


PyMODINIT_FUNC
PyInit__rt(void)
{
    if (paal_rt_ensure_lock() < 0) {
        return nullptr;
    }
    return PyModuleDef_Init(&paal_rt_module);
}
