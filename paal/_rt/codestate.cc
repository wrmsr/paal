// Per-code runtime state (co_extra), runtime lock, active session list, fast-entry registry, single-threaded
// fast-path head, and compile/tier-up request queues.

#include "python.hh"

#include <stdint.h>
#include <string.h>

#include <new>
#include <string>
#include <vector>

#include "codememory.hh"
#include "codestate.hh"
#include "eval.hh"
#include "raii.hh"
#include "reclaim.hh"
#include "registry.hh"
#include "rt.hh"

#include "internal/pycore_ceval.h"
#include "internal/pycore_lock.h"
#include "internal/pycore_runtime_structs.h"


namespace rt {


static PyMutex rt_lock = {0};
RtState *active_states = nullptr;
static PyMutex fast_list_mutex;
static CodeState *fast_states_head = nullptr;
uint64_t live_generation = 0;

uintptr_t st_head = 0;
uintptr_t st_expected_head = 0;
Py_ssize_t st_worker_count = 0;

// A per-code-object slot (co_extra) holds this code's RtCodeState - the PEP 523 companion mechanism for hanging JIT
// data off a code object with no co_consts pollution and no side registry. The index is registered once per process;
// the freefunc below reaps the state when the code object is collected. `generation` distinguishes install sessions.
Py_ssize_t extra_index = -1;
uint64_t generation_counter = 0;
int sync_mode = 0;


// === Runtime lock & active session list ===


int
ensure_lock()
{
    return 0;
}


void
lock_runtime()
{
    // Detaching `PyMutex_Lock` (NOT `PyThread_acquire_lock` / `_Py_LOCK_DONT_DETACH`): holders inside
    // `RuntimeLockGuard` call CPython APIs such as `PyUnstable_Code_SetExtra` (`Py_BEGIN_CRITICAL_SECTION(co)`) and
    // `Py_CLEAR` that may detach and park on `_PyEval_StopTheWorld` (`gc.collect()`, `sys.monitoring.set_events()`).
    // Waiters MUST detach on contention so they cannot deadlock a stop-the-world waiting for the holder.
    PyMutex_Lock(&rt_lock);
}


void
unlock_runtime()
{
    PyMutex_Unlock(&rt_lock);
}


RtState *
find_active_state(PyInterpreterState *interp)
{
    RtState *state = active_states;
    while (state != nullptr) {
        if (state->installed && state->interp == interp) {
            return state;
        }
        state = state->next_active;
    }
    return nullptr;
}


// === Fast-entry linked list ===


void
fast_list_link(CodeState *cs)
{
    PyMutexNoDetachGuard guard(&fast_list_mutex);
    if (!cs->fast_linked) {
        cs->fast_prev = nullptr;
        cs->fast_next = fast_states_head;
        if (fast_states_head != nullptr) {
            fast_states_head->fast_prev = cs;
        }
        fast_states_head = cs;
        cs->fast_linked = 1;
    }
}


void
fast_list_unlink(CodeState *cs)
{
    PyMutexNoDetachGuard guard(&fast_list_mutex);
    if (cs->fast_linked) {
        if (cs->fast_prev != nullptr) {
            cs->fast_prev->fast_next = cs->fast_next;
        }
        else if (fast_states_head == cs) {
            fast_states_head = cs->fast_next;
        }
        if (cs->fast_next != nullptr) {
            cs->fast_next->fast_prev = cs->fast_prev;
        }
        cs->fast_prev = nullptr;
        cs->fast_next = nullptr;
        cs->fast_linked = 0;
    }
}


void
fast_list_clear_all()
{
    PyMutexNoDetachGuard guard(&fast_list_mutex);
    CodeState *cur = fast_states_head;
    fast_states_head = nullptr;
    while (cur != nullptr) {
        CodeState *nxt = cur->fast_next;
        _Py_atomic_store_ptr_release(&cur->fast_gen_entry, nullptr);
        _Py_atomic_store_ptr_release(&cur->fast_direct_entry, nullptr);
        _Py_atomic_store_ptr_release(&cur->fast_frameless_entry, nullptr);
        _Py_atomic_store_ptr_release(&cur->fast_unboxed_target, nullptr);
        cur->fast_prev = nullptr;
        cur->fast_next = nullptr;
        cur->fast_linked = 0;
        cur = nxt;
    }
}


// === Per-code co_extra state ===


// The freefunc registered with the co_extra index: reap a code's RtCodeState when the code object is collected. Runs
// on whatever thread drops the code's last reference; the code is being torn down, so nothing else references its state
// concurrently and no runtime lock is needed. `code` is borrowed (do not decref); we own code_mem/metadata/reason.
static void
free_code_state(void *ptr)
{
    CodeState *code_state = static_cast<CodeState *>(ptr);
    if (code_state == nullptr) {
        return;
    }
    fast_list_unlink(code_state);
    live_list_unlink(code_state);
    Py_XDECREF(code_state->failure_reason);
    Py_XDECREF(code_state->code_mem);
    Py_XDECREF(code_state->metadata);
    Py_XDECREF(code_state->hookless_func_wref);
    PyMem_RawFree(code_state->owned_unboxed_target);
    PyMem_RawFree(code_state);
}


// Reserve our per-code co_extra slot, once per process (indices are not reclaimable). Called wherever a code state can
// be created - not only by install(): the queue / disable / attach entry points work before any install too, and with
// no index they handed CPython -1 (a SystemError) - which a test order that always installed first had hidden.
int
ensure_extra_index()
{
    if (extra_index < 0) {
        extra_index = PyUnstable_Eval_RequestCodeExtraIndex(free_code_state);
        if (extra_index < 0) {
            PyErr_SetString(PyExc_RuntimeError, "could not reserve a code-extra index");
            return -1;
        }
    }
    return 0;
}


void
cs_refresh_fast(CodeState *cs)
{
    uint64_t live = _Py_atomic_load_uint64_relaxed(&live_generation);
    uint64_t gen = _Py_atomic_load_uint64_relaxed(&cs->generation);
    int status = _Py_atomic_load_int_acquire(&cs->status);
    void *entry = _Py_atomic_load_ptr_acquire(&cs->entry);
    void *direct = _Py_atomic_load_ptr_acquire(&cs->direct);
    void *frameless = _Py_atomic_load_ptr_acquire(&cs->frameless);
    void *unboxed = _Py_atomic_load_ptr_acquire(&cs->unboxed_target);
    uint64_t tier_up_at = _Py_atomic_load_uint64_relaxed(&cs->tier_up_at);
    uint8_t cold_probe = _Py_atomic_load_uint8_relaxed(&cs->cold_probe_state);
    bool ok = (
        live != 0 && gen == live && status == CODE_READY && entry != nullptr &&
        tier_up_at == 0 && cold_probe != 1
    );
    void *fg = (ok && !_Py_atomic_load_int_relaxed(&sync_mode)) ? entry : nullptr;
    void *fd = (ok && direct != nullptr) ? entry : nullptr;
    void *ff = (ok && frameless != nullptr) ? frameless : nullptr;
    void *fu = (ok && unboxed != nullptr) ? unboxed : nullptr;
    _Py_atomic_store_ptr_release(&cs->fast_gen_entry, fg);
    _Py_atomic_store_ptr_release(&cs->fast_direct_entry, fd);
    _Py_atomic_store_ptr_release(&cs->fast_frameless_entry, ff);
    _Py_atomic_store_ptr_release(&cs->fast_unboxed_target, fu);
    if (fg != nullptr || fd != nullptr || ff != nullptr || fu != nullptr) {
        fast_list_link(cs);
    }
    else {
        fast_list_unlink(cs);
    }
}


void
cs_detach_for_recompile_locked(CodeState *cs, bool for_storm)
{
    if (cs_status(cs) != CODE_READY) {
        return;
    }
    void *cur_entry = _Py_atomic_load_ptr_acquire(&cs->entry);
    if (cur_entry == nullptr) {
        return;
    }
    _Py_atomic_store_ptr_release(&cs->saved_entry, cur_entry);
    cs->saved_direct = _Py_atomic_load_ptr_acquire(&cs->direct);
    cs->saved_frameless = _Py_atomic_load_ptr_acquire(&cs->frameless);
    cs->saved_unboxed_target = static_cast<UnboxedTarget *>(_Py_atomic_load_ptr_acquire(&cs->unboxed_target));
    cs->detached_for_storm = for_storm ? 1 : 0;
    _Py_atomic_store_uint64_relaxed(&cs->detached_calls, 0);
    _Py_atomic_store_ptr_release(&cs->entry, nullptr);
    _Py_atomic_store_ptr_release(&cs->direct, nullptr);
    _Py_atomic_store_ptr_release(&cs->frameless, nullptr);
    _Py_atomic_store_ptr_release(&cs->unboxed_target, nullptr);
    cs_refresh_fast(cs);
}


void
cs_restore_detached_locked(CodeState *cs)
{
    void *saved = _Py_atomic_load_ptr_acquire(&cs->saved_entry);
    if (saved == nullptr) {
        return;
    }
    void *saved_dir = cs->saved_direct;
    void *saved_fl = cs->saved_frameless;
    UnboxedTarget *saved_ub = cs->saved_unboxed_target;
    _Py_atomic_store_ptr_release(&cs->saved_entry, nullptr);
    cs->saved_direct = nullptr;
    cs->saved_frameless = nullptr;
    cs->saved_unboxed_target = nullptr;
    cs->detached_for_storm = 0;
    _Py_atomic_store_uint64_relaxed(&cs->detached_calls, 0);
    if (cs_status(cs) == CODE_READY && _Py_atomic_load_ptr_acquire(&cs->entry) == nullptr) {
        _Py_atomic_store_ptr_release(&cs->direct, saved_dir);
        _Py_atomic_store_ptr_release(&cs->frameless, saved_fl);
        _Py_atomic_store_ptr_release(&cs->unboxed_target, saved_ub);
        _Py_atomic_store_ptr_release(&cs->entry, saved);
        cs_refresh_fast(cs);
    }
}


CodeState *
get_or_create_code_state(RtState *state, PyCodeObject *code)
{
    CodeState *code_state = find_code_state(state, code);
    if (code_state != nullptr) {
        // A state from a previous install session: an already-compiled (READY) or already-failed result is
        // session-independent and reused as-is (no recompile churn). But a QUEUED state is stale - its request was
        // dropped when the prior session's queue was released - so re-count it. Adopt the current generation either way.
        uint64_t state_gen = _Py_atomic_load_uint64_relaxed(&state->generation);
        uint64_t want_gen = state_gen != 0 ? state_gen : UINT64_MAX;
        uint64_t generation = _Py_atomic_load_uint64_relaxed(&code_state->generation);
        if (generation != want_gen) {
            int status = _Py_atomic_load_int_acquire(&code_state->status);
            if (generation < state->reuse_from && (status == CODE_READY || status == CODE_FAILED)) {
                // ... unless the session was another engine's (install's `fresh`): its code is not what this engine
                // would have made, nor its failure this engine's. Counted again, and compiled again by the engine
                // there is now. Retire any superseded code via Design A deferred reclamation and unlink it from the
                // Stage 3 live-code budget so stale bytes cannot remain pinned in `g_active_code_bytes`.
                RetiredCompile retired;
                bool has_retired = false;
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
                    has_retired = true;
                }
                _Py_atomic_store_uint64_relaxed(&code_state->counter, 0);
                _Py_atomic_store_uint64_relaxed(&code_state->tier_up_at, 0);
                _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_IDLE);
                _Py_atomic_store_uint8_release(&code_state->cold_probe_state, 0);
                _Py_atomic_store_ptr_release(&code_state->saved_entry, nullptr);
                code_state->saved_direct = nullptr;
                code_state->saved_frameless = nullptr;
                code_state->saved_unboxed_target = nullptr;
                _Py_atomic_store_ptr_release(&code_state->active_dep_valid, nullptr);
                _Py_atomic_store_uint64_relaxed(&code_state->detached_calls, 0);
                _Py_atomic_store_int64_relaxed(&code_state->deopt_window_start_ns, 0);
                _Py_atomic_store_uint64_relaxed(
                    &code_state->deopt_window_base, _Py_atomic_load_uint64_relaxed(&code_state->deopts));
                _Py_atomic_store_int64_relaxed(&code_state->last_storm_ns, 0);
                _Py_atomic_store_uint32_relaxed(&code_state->storm_recompiles, 0);
                code_state->detached_for_storm = 0;
                _Py_atomic_store_ptr_release(&code_state->direct, nullptr);
                _Py_atomic_store_ptr_release(&code_state->frameless, nullptr);
                _Py_atomic_store_ptr_release(&code_state->unboxed_target, nullptr);
                _Py_atomic_store_ptr_release(&code_state->entry, nullptr);
                _Py_atomic_store_int_release(&code_state->status, CODE_COUNTING);
                cs_refresh_fast(code_state);
                if (has_retired) {
                    live_list_unlink(code_state);
                    reclaim_enqueue(retired);
                }
            }
            else if (status == CODE_QUEUED) {
                _Py_atomic_store_uint64_relaxed(&code_state->counter, 0);
                _Py_atomic_store_int_release(&code_state->status, CODE_COUNTING);
            }
            // ... and so is a tier-up request that was still waiting (docs/63): it went with the prior session's
            // queue, its flag left set - holding off every later request - and its count zeroed when it was queued.
            // The code would stay at the tier it had for good. Armed again, for its next native call.
            if (_Py_atomic_load_int_acquire(&code_state->tier_up_queued) != TIER_UP_IDLE) {
                _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_IDLE);
                cs_restore_detached_locked(code_state);
                _Py_atomic_store_uint64_relaxed(
                    &code_state->tier_up_at, _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + 1);
            }
            _Py_atomic_store_uint32_relaxed(&code_state->hookless_queued, 0);
            _Py_atomic_store_uint8_relaxed(&code_state->hookless_self_queued, 0);
            Py_CLEAR(code_state->hookless_func_wref);
            _Py_atomic_store_uint8_relaxed(&code_state->self_code, 0);
            _Py_atomic_store_uint64_relaxed(&code_state->generation, want_gen);
            cs_refresh_fast(code_state);
        }
        return code_state;
    }

    if (ensure_extra_index() < 0) {
        return nullptr;
    }

    code_state = static_cast<CodeState *>(PyMem_RawMalloc(sizeof(*code_state)));
    if (code_state == nullptr) {
        PyErr_NoMemory();
        return nullptr;
    }

    code_state->code = code;  // borrowed: the state lives on this code's co_extra and is freed with it
    code_state->framesize = code->co_framesize;
    code_state->nlocalsplus = code->co_nlocalsplus;
    code_state->exact_args =
        ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) == CO_OPTIMIZED &&
            code->co_kwonlyargcount == 0) ? code->co_argcount : -1;
    code_state->direct_args =
        ((code->co_flags & (CO_VARARGS | CO_VARKEYWORDS | CO_OPTIMIZED)) == CO_OPTIMIZED)
            ? (code->co_argcount + code->co_kwonlyargcount) : -1;
    code_state->counter = 0;
    code_state->status = CODE_COUNTING;
    code_state->failure_reason = nullptr;
    code_state->entry = nullptr;
    code_state->direct = nullptr;
    code_state->frameless = nullptr;
    code_state->unboxed_target = nullptr;
    code_state->fast_direct_entry = nullptr;
    code_state->fast_gen_entry = nullptr;
    code_state->fast_frameless_entry = nullptr;
    code_state->fast_unboxed_target = nullptr;
    code_state->fast_prev = nullptr;
    code_state->fast_next = nullptr;
    code_state->fast_linked = 0;
    code_state->code_mem = nullptr;
    code_state->metadata = nullptr;
    code_state->native_calls = 0;
    code_state->deopts = 0;
    uint64_t state_gen = _Py_atomic_load_uint64_relaxed(&state->generation);
    code_state->generation = state_gen != 0 ? state_gen : UINT64_MAX;
    code_state->tier_up_at = 0;
    code_state->tier_up_queued = 0;
    _Py_atomic_store_int_relaxed(&code_state->run_under_monitoring, 0);
    code_state->hookless_queued = 0;
    code_state->hookless_func_wref = nullptr;
    code_state->owned_unboxed_target = nullptr;
    code_state->live_prev = nullptr;
    code_state->live_next = nullptr;
    code_state->live_linked = 0;
    code_state->active_code_bytes = 0;
    code_state->active_deopt_bytes = 0;
    code_state->retired_count = 0;
    code_state->last_used_ns = 0;
    code_state->cold_probe_state = 0;
    code_state->had_frameless = 0;
    code_state->had_unboxed = 0;
    code_state->active_pool = 0;
    for (int i = 0; i < DEOPT_SITES; i++) {
        code_state->deopt_site_off[i] = UINT32_MAX;
        code_state->deopt_site_n[i] = 0;
    }
    code_state->saved_entry = nullptr;
    code_state->saved_direct = nullptr;
    code_state->saved_frameless = nullptr;
    code_state->saved_unboxed_target = nullptr;
    code_state->active_dep_valid = nullptr;
    code_state->deopts_at_attach = 0;
    code_state->detached_calls = 0;
    code_state->deopt_window_start_ns = 0;
    code_state->deopt_window_base = 0;
    code_state->last_storm_ns = 0;
    code_state->storm_recompiles = 0;
    code_state->detached_for_storm = 0;
    code_state->self_code = 0;
    code_state->hookless_self_queued = 0;

    if (PyUnstable_Code_SetExtra(reinterpret_cast<PyObject *>(code), extra_index, code_state) != 0) {
        PyMem_RawFree(code_state);
        return nullptr;
    }
    return code_state;
}


// Count a deopt at `off` in the code state's small site table (docs/53): the slot holding `off`, else an empty one
// claimed by compare-exchange (a racing claim of the same offset is seen as the hit it is). Beyond PAAL_DEOPT_SITES
// distinct sites the rest go unrecorded; the counts are relaxed - advisory to the runtime's storm policy, never
// load-bearing.
void
cs_note_deopt_site(CodeState *code_state, uint32_t off)
{
    for (int i = 0; i < DEOPT_SITES; i++) {
        uint32_t cur = _Py_atomic_load_uint32_relaxed(&code_state->deopt_site_off[i]);
        if (cur == UINT32_MAX) {
            if (!_Py_atomic_compare_exchange_uint32(&code_state->deopt_site_off[i], &cur, off) && cur != off) {
                continue;  // another thread claimed this slot for a different site
            }
            cur = off;
        }
        if (cur == off) {
            _Py_atomic_add_uint32(&code_state->deopt_site_n[i], 1);
            return;
        }
    }
}


const char *
code_status_name(CodeStatus status)
{
    switch (status) {
        case CODE_COUNTING:
            return "COUNTING";
        case CODE_QUEUED:
            return "QUEUED";
        case CODE_DISABLED:
            return "DISABLED";
        case CODE_FAILED:
            return "FAILED";
        case CODE_READY:
            return "READY";
    }
    return "UNKNOWN";
}


// === Compile & tier-up queues ===


// FIFOs of requests awaiting a compile (ring buffers of strong references). Two of them (docs/49): tier-ups -
// functions already compiled at baseline that have run hot - are served before first compiles, so a hot function's
// optimizing compile does not wait behind every function the program touched once. (A caller tiered up before its
// callees have compiled inlines nothing of them; the bounded re-tier, docs/33, recompiles it once they have recorded
// feedback.)

// What a request takes from the frame it is made for (docs/63; see PaalRequestOrigin), before the runtime lock: two
// pointers read and a weak reference made - nothing that waits on anything, the frame being one the hook has not
// linked into the thread's chain yet. A frame resumed with an exception - throw() into a generator - arrives with
// that exception set, and then nothing is done that could fail, or would have to clear it: the addresses only.
RequestOrigin
origin_of_frame(_PyInterpreterFrame *frame)
{
    RequestOrigin origin = {nullptr, 0, 0};
    if (frame == nullptr || frame->f_globals == nullptr || frame->f_builtins == nullptr) {
        return origin;
    }
    origin.globals_addr = reinterpret_cast<uintptr_t>(frame->f_globals);
    origin.builtins_addr = reinterpret_cast<uintptr_t>(frame->f_builtins);
    // On self-accel scratch threads, skip allocating a GC-tracked PyWeakref_NewRef so scratch mimalloc segments
    // stay 100% free of surviving objects; `_dicts_of` resolves module dicts cleanly via `(globals_addr, builtins_addr)`.
    if (!tls_self && !PyErr_Occurred() && PyStackRef_FunctionCheck(frame->f_funcobj)) {
        origin.function_ref = PyWeakref_NewRef(PyStackRef_AsPyObjectBorrow(frame->f_funcobj), nullptr);
        if (origin.function_ref == nullptr) {
            PyErr_Clear();
        }
    }
    return origin;
}


void
origin_clear(RequestOrigin *origin)
{
    Py_CLEAR(origin->function_ref);
    origin->globals_addr = 0;
    origin->builtins_addr = 0;
}


// `origin`'s references move into the queue (it is left empty); null, a request from outside the hook.
static int
queue_push(CodeQueue *q, PyCodeObject *code, RequestOrigin *origin)
{
    if (q->len == q->cap) {
        Py_ssize_t new_cap = q->cap == 0 ? 16 : q->cap * 2;
        CompileRequest *buf = static_cast<CompileRequest *>(PyMem_RawMalloc(
            static_cast<size_t>(new_cap) * sizeof(*buf)
        ));
        if (buf == nullptr) {
            PyErr_NoMemory();
            return -1;
        }

        for (Py_ssize_t i = 0; i < q->len; i++) {
            Py_ssize_t old_index = q->head + i;
            if (old_index >= q->cap) {
                old_index -= q->cap;
            }
            buf[i] = q->buf[old_index];
        }

        PyMem_RawFree(q->buf);
        q->buf = buf;
        q->head = 0;
        q->cap = new_cap;
    }

    Py_ssize_t index = q->head + q->len;
    if (index >= q->cap) {
        index -= q->cap;
    }

    Py_INCREF(code);
    q->buf[index].code = code;
    if (origin != nullptr) {
        q->buf[index].origin = *origin;
        *origin = RequestOrigin{nullptr, 0, 0};
    }
    else {
        q->buf[index].origin = RequestOrigin{nullptr, 0, 0};
    }
    q->len++;
    return 0;
}


// The hottest entry first (docs/54): a queued first compile keeps counting its calls (the hook bumps a QUEUED code's
// counter too), a queued tier-up has its native_calls; the entry with the largest count is swapped to the head and
// taken. A scan of the ring per take - a few hundred loads against a compile of hundreds of milliseconds - so the
// program's hot path compiles before the functions it touched once, and the request time falls sooner.
// ... but only by a clear margin: an entry jumps the queue when it has been called PAAL_PRIORITY_MARGIN times more
// than the head, else the order stays first-come - a function called once is not starved by the dozen a test's
// machinery touched a few times, while a serving program's hot path (thousands of calls while it waits) goes first.
#define PRIORITY_MARGIN 64

static void
queue_hottest_to_head(CodeQueue *q, RtState *state, bool tier_up)
{
    Py_ssize_t best = 0;
    uint64_t best_count = 0;
    uint64_t best_score = 0;
    uint64_t head_count = 0;
    uint64_t head_score = 0;
    for (Py_ssize_t i = 0; i < q->len; i++) {
        Py_ssize_t index = q->head + i;
        if (index >= q->cap) {
            index -= q->cap;
        }
        PyCodeObject *code = q->buf[index].code;
        CodeState *code_state = find_code_state(state, code);
        uint64_t count = 0;
        if (code_state != nullptr) {
            if (tier_up) {
                uint64_t deopts = _Py_atomic_load_uint64_relaxed(&code_state->deopts);
                uint64_t deopts_base = _Py_atomic_load_uint64_relaxed(&code_state->deopts_at_attach);
                uint64_t recent_deopts = deopts > deopts_base ? (deopts - deopts_base) : 0;
                uint64_t detached = _Py_atomic_load_uint64_relaxed(&code_state->detached_calls);
                count = _Py_atomic_load_uint64_relaxed(&code_state->native_calls) + recent_deopts + detached;
            }
            else {
                count = _Py_atomic_load_uint64_relaxed(&code_state->counter);
            }
        }
        // Smith's-rule priority score: hotness divided by estimated compile cost (bytecode size + smoothing) so small
        // hot functions jump ahead of multi-kilobyte cold/lukewarm compiles under large-app queue bursts.
        uint64_t bc_bytes = code != nullptr ? (static_cast<uint64_t>(Py_SIZE(code)) * sizeof(_Py_CODEUNIT)) : 0;
        uint64_t denom = bc_bytes + 256;
        uint64_t score = (count < (UINT64_MAX >> 12))
            ? ((count << 12) / denom)
            : (count / ((denom >> 12) ? (denom >> 12) : 1));
        if (i == 0) {
            head_count = count;
            head_score = score;
        }
        if (i == 0 || score > best_score || (score == best_score && count > best_count)) {
            best = index;
            best_count = count;
            best_score = score;
        }
    }
    bool hot_enough = (
        best_count >= head_count + PRIORITY_MARGIN ||
        (best_count >= 16 && best_score > 0 && (best_score / 4) >= head_score)
    );
    if (best != q->head && hot_enough) {
        CompileRequest tmp = q->buf[q->head];
        q->buf[q->head] = q->buf[best];
        q->buf[best] = tmp;
    }
}


// The head request, its references the caller's now; `code` null when the queue is empty.
static CompileRequest
queue_take(CodeQueue *q)
{
    CompileRequest request = {nullptr, {nullptr, 0, 0}};
    if (q->len == 0) {
        return request;
    }

    request = q->buf[q->head];
    q->buf[q->head] = CompileRequest{nullptr, {nullptr, 0, 0}};
    q->head++;
    if (q->head == q->cap) {
        q->head = 0;
    }
    q->len--;

    if (q->len == 0) {
        q->head = 0;
    }

    return request;
}


// Emptying a queue is two steps (docs/63): detached under the runtime lock - the queue left empty, what it held
// handed to the caller - and released after it. A request's reference may be the last to its code object, and what
// runs when that goes (its co_extra reaped, whatever its constants' going sets off) is not for under the lock.
static CodeQueue
queue_detach(CodeQueue *q)
{
    CodeQueue detached = *q;
    q->buf = nullptr;
    q->head = 0;
    q->len = 0;
    q->cap = 0;
    return detached;
}


static void
queue_release(CodeQueue *q)
{
    for (Py_ssize_t i = 0; i < q->len; i++) {
        Py_ssize_t index = q->head + i;
        if (index >= q->cap) {
            index -= q->cap;
        }
        Py_CLEAR(q->buf[index].code);
        origin_clear(&q->buf[index].origin);
    }

    PyMem_RawFree(q->buf);
    q->buf = nullptr;
    q->head = 0;
    q->len = 0;
    q->cap = 0;
}


int
queue_traverse(CodeQueue *q, visitproc visit, void *arg)
{
    for (Py_ssize_t i = 0; i < q->len; i++) {
        Py_ssize_t index = q->head + i;
        if (index >= q->cap) {
            index -= q->cap;
        }
        Py_VISIT(q->buf[index].code);
        Py_VISIT(q->buf[index].origin.function_ref);
    }
    return 0;
}


// A tier-up is requested from several places (the call count, a callee landing, a deopt storm; docs/50): while one
// request waits in the queue or is actively compiling on a worker thread, duplicate storm enqueues are dropped so
// multiple compile workers never race to compile stale copies of the same code object. Explicit wakeups
// (`request_tier_up`) and newly-armed `tier_up_at` thresholds arriving while in-flight transition to REQUEUE so they
// are re-enqueued atomically once the active compile finishes. The flag is read and written under the runtime lock.
// `origin` (see paal_rt_queue_push): moved into the queue when the request is queued, the caller's still when not.
static inline void
refresh_effective_threshold_locked(RtState *state)
{
    uint64_t base = state->threshold;
    Py_ssize_t qlen = state->compile_queue.len;
    uint64_t eff = base;
    if (qlen > BACKPRESSURE_QUEUE_SOFT && base < (UINT64_MAX / 64)) {
        uint64_t excess = static_cast<uint64_t>(qlen - BACKPRESSURE_QUEUE_SOFT);
        uint64_t step = base > 4 ? base : 4;
        uint64_t mult = excess / 16;
        if (mult > 63) {
            mult = 63;
        }
        eff = base + mult * step;
    }
    _Py_atomic_store_uint64_relaxed(&state->effective_threshold, eff);
}


int
parse_self_prefixes(PyObject *prefixes_obj, void **out)
{
    *out = nullptr;
    if (prefixes_obj == nullptr || prefixes_obj == Py_None) {
        return 0;
    }
    PyRef seq = PyRef::steal(PySequence_Fast(prefixes_obj, "self_prefixes must be a sequence of str"));
    if (!seq) {
        return -1;
    }
    auto *vec = new (std::nothrow) std::vector<std::string>();
    if (vec == nullptr) {
        PyErr_NoMemory();
        return -1;
    }
    Py_ssize_t n = PySequence_Fast_GET_SIZE(seq.get());
    PyObject **items = PySequence_Fast_ITEMS(seq.get());
    try {
        vec->reserve(static_cast<size_t>(n));
        for (Py_ssize_t i = 0; i < n; i++) {
            if (!PyUnicode_Check(items[i])) {
                delete vec;
                PyErr_SetString(PyExc_TypeError, "self_prefixes entries must be str");
                return -1;
            }
            Py_ssize_t len = 0;
            const char *s = PyUnicode_AsUTF8AndSize(items[i], &len);
            if (s == nullptr) {
                delete vec;
                return -1;
            }
            if (len > 0) {
                vec->emplace_back(s, static_cast<size_t>(len));
            }
        }
    } catch (...) {
        delete vec;
        PyErr_NoMemory();
        return -1;
    }
    *out = vec;
    return 0;
}


void *
swap_self_prefixes_locked(RtState *state, void *prefixes)
{
    void *old = state->self_prefixes;
    state->self_prefixes = prefixes;
    return old;
}


void
free_self_prefixes(void *prefixes)
{
    delete static_cast<std::vector<std::string> *>(prefixes);
}


bool
cs_is_self_eligible_locked(RtState *state, CodeState *cs, PyCodeObject *code)
{
    uint8_t tag = _Py_atomic_load_uint8_relaxed(&cs->self_code);
    if (tag != 0) {
        return tag == 1;
    }
    bool match = false;
    // Skip generators/coroutines (mostly short-lived `<genexpr>` comprehensions in compiler passes) and huge
    // multi-kilobyte dispatch functions whose one-time compile cost exceeds live no-vault payback.
    bool is_gen = (code->co_flags & (CO_GENERATOR | CO_COROUTINE | CO_ASYNC_GENERATOR)) != 0;
    uint64_t max_bc = _Py_atomic_load_uint64_relaxed(&state->self_max_bytecode);
    uint64_t bc_bytes = static_cast<uint64_t>(Py_SIZE(code)) * sizeof(_Py_CODEUNIT);
    const auto *prefixes = static_cast<const std::vector<std::string> *>(state->self_prefixes);
    if (!is_gen && (max_bc == 0 || bc_bytes <= max_bc) &&
            prefixes != nullptr && !prefixes->empty() && code->co_filename != nullptr &&
            PyUnicode_Check(code->co_filename)) {
        const char *fname = nullptr;
        Py_ssize_t flen = 0;
        if (PyUnicode_IS_ASCII(code->co_filename)) {
            fname = reinterpret_cast<const char *>(PyUnicode_DATA(code->co_filename));
            flen = PyUnicode_GET_LENGTH(code->co_filename);
        }
        else {
            fname = PyUnicode_AsUTF8AndSize(code->co_filename, &flen);
            if (fname == nullptr) {
                PyErr_Clear();
            }
        }
        if (fname != nullptr && flen > 0) {
            size_t ulen = static_cast<size_t>(flen);
            for (const std::string &p : *prefixes) {
                if (ulen >= p.size() && memcmp(fname, p.data(), p.size()) == 0) {
                    match = true;
                    break;
                }
            }
        }
    }
    _Py_atomic_store_uint8_relaxed(&cs->self_code, match ? 1u : 2u);
    return match;
}


bool
cs_is_self_eligible(RtState *state, CodeState *cs, PyCodeObject *code)
{
    uint8_t tag = _Py_atomic_load_uint8_relaxed(&cs->self_code);
    if (tag != 0) {
        return tag == 1;
    }
    RuntimeLockGuard guard;
    return cs_is_self_eligible_locked(state, cs, code);
}


int
enqueue_code_locked(
    RtState *state,
    CodeState *code_state,
    PyCodeObject *code,
    bool tier_up,
    RequestOrigin *origin,
    bool requeue_if_in_flight,
    bool is_self
) {
    if (!tier_up) {
        CodeQueue *q = is_self ? &state->self_compile_queue : &state->compile_queue;
        int rc = queue_push(q, code, origin);
        if (rc == 0 && !is_self) {
            refresh_effective_threshold_locked(state);
        }
        return rc;
    }
    int cur_q = _Py_atomic_load_int_acquire(&code_state->tier_up_queued);
    if (cur_q != TIER_UP_IDLE) {
        if (requeue_if_in_flight && cur_q == TIER_UP_IN_FLIGHT) {
            _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_REQUEUE);
        }
        return 0;
    }
    CodeQueue *tq = is_self ? &state->self_tier_up_queue : &state->tier_up_queue;
    int rc = queue_push(tq, code, origin);
    if (rc == 0) {
        _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_QUEUED);
    }
    return rc;
}


// Tier-ups first (docs/49), but not forever: after three in a row with a first compile waiting, the first compile
// goes - a program's hot path recompiles promptly, and nothing starves behind it (docs/50).
#define TIER_UP_STREAK 3

static CompileRequest
take_tier_up_locked(
    RtState *state,
    CodeQueue *tq,
    bool mark_in_flight,
    bool *was_tier_up
) {
    queue_hottest_to_head(tq, state, true);
    CompileRequest request = queue_take(tq);
    CodeState *code_state = request.code != nullptr ? find_code_state(state, request.code) : nullptr;
    if (code_state != nullptr) {
        _Py_atomic_store_int_release(
            &code_state->tier_up_queued,
            mark_in_flight ? TIER_UP_IN_FLIGHT : TIER_UP_IDLE
        );
        if (!mark_in_flight) {
            cs_restore_detached_locked(code_state);
        }
    }
    if (was_tier_up != nullptr) {
        *was_tier_up = true;
    }
    return request;
}


CompileRequest
take_compile_request_locked(RtState *state, bool mark_in_flight, bool *was_tier_up)
{
    bool has_user = (state->tier_up_queue.len != 0 || state->compile_queue.len != 0);
    bool has_self = (state->self_tier_up_queue.len != 0 || state->self_compile_queue.len != 0);
    bool take_self = has_self && (
        !has_user ||
        (state->self_interleave > 0 && state->self_user_streak >= state->self_interleave)
    );

    if (take_self) {
        state->self_user_streak = 0;
        if (
            state->self_tier_up_queue.len != 0 &&
            (state->self_compile_queue.len == 0 || state->self_tier_up_streak < TIER_UP_STREAK)
        ) {
            state->self_tier_up_streak++;
            return take_tier_up_locked(state, &state->self_tier_up_queue, mark_in_flight, was_tier_up);
        }
        state->self_tier_up_streak = 0;
        queue_hottest_to_head(&state->self_compile_queue, state, false);
        if (was_tier_up != nullptr) {
            *was_tier_up = false;
        }
        return queue_take(&state->self_compile_queue);
    }

    if (has_user && has_self) {
        state->self_user_streak++;
    }
    else if (!has_self) {
        state->self_user_streak = 0;
    }

    if (
        state->tier_up_queue.len != 0 &&
        (state->compile_queue.len == 0 || state->tier_up_streak < TIER_UP_STREAK)
    ) {
        state->tier_up_streak++;
        return take_tier_up_locked(state, &state->tier_up_queue, mark_in_flight, was_tier_up);
    }
    state->tier_up_streak = 0;
    queue_hottest_to_head(&state->compile_queue, state, false);
    if (was_tier_up != nullptr) {
        *was_tier_up = false;
    }
    CompileRequest req = queue_take(&state->compile_queue);
    refresh_effective_threshold_locked(state);
    return req;
}


// All four queues, emptied: under the runtime lock, into `detached`, which the caller releases with
// paal_rt_release_detached_queues once the lock is dropped.
void
detach_compile_queues(RtState *state, CodeQueue detached[4])
{
    detached[0] = queue_detach(&state->tier_up_queue);
    detached[1] = queue_detach(&state->compile_queue);
    detached[2] = queue_detach(&state->self_tier_up_queue);
    detached[3] = queue_detach(&state->self_compile_queue);
    state->tier_up_streak = 0;
    state->self_tier_up_streak = 0;
    state->self_user_streak = 0;
    refresh_effective_threshold_locked(state);
}


void
release_detached_queues(CodeQueue detached[4])
{
    for (int i = 0; i < 4; i++) {
        queue_release(&detached[i]);
    }
}


// Enqueue under the runtime lock, after this caller claimed the transition. A session that was uninstalled meanwhile
// has released its queue: hand the state back to COUNTING rather than enqueue into a dead session.
// `frame` is the frame the request is made for: the request carries where it came from (docs/63), taken before the
// lock and - when the request was not queued after all - let go of after it.
// A request that could not be queued for want of memory is simply not made (docs/63, docs/68): a first compile's is
// asked for again by a later call - the state goes back to `revert_status` - and a tier-up's is not. Nothing here
// fails: the callers are the eval-frame hook, which goes on to run the frame, and the JIT being unable to queue a
// compile is no reason for a call to raise MemoryError where the interpreter would have run the function (nor may the
// frame be abandoned unrun: it owns its arguments). And the exception state is left as it was found - a frame being
// resumed by gen.throw() arrives with its exception set, which a MemoryError raised here would have replaced.
bool
sync_eval_event_pending()
{
    PyThreadState *tstate = _PyThreadState_GET();
    if (tstate == nullptr) {
        return false;
    }
    constexpr uintptr_t defer_mask = _PY_SIGNALS_PENDING_BIT | _PY_ASYNC_EXCEPTION_BIT;
    return (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & defer_mask) != 0;
}


bool
invoke_sync_callback(PyObject *sync_cb)
{
    if (sync_cb == nullptr || tls_disabled) {
        Py_XDECREF(sync_cb);
        return true;
    }

    PyObject *saved_exc = PyErr_GetRaisedException();
    bool prev_disabled = tls_disabled;
    tls_disabled = true;
    PyObject *res = PyObject_CallNoArgs(sync_cb);
    tls_disabled = prev_disabled;
    Py_DECREF(sync_cb);

    if (res == nullptr) {
        Py_XDECREF(saved_exc);
        return false;
    }

    Py_DECREF(res);
    if (saved_exc != nullptr) {
        PyErr_SetRaisedException(saved_exc);
    }
    return true;
}


bool
drain_sync_pending(RtState *state)
{
    if (_Py_atomic_load_int_acquire(&state->sync_pending) == 0 || tls_disabled || sync_eval_event_pending()) {
        return true;
    }

    PyObject *sync_cb = nullptr;
    {
        RuntimeLockGuard guard;
        if (
            state->installed &&
            state->sync_callback != nullptr &&
            _Py_atomic_load_int_relaxed(&state->sync_pending) != 0
        ) {
            _Py_atomic_store_int_release(&state->sync_pending, 0);
            sync_cb = Py_NewRef(state->sync_callback);
        }
    }

    if (sync_cb == nullptr) {
        return true;
    }

    return invoke_sync_callback(sync_cb);
}


bool
enqueue_claimed(
    RtState *state,
    CodeState *code_state,
    PyCodeObject *code,
    int revert_status,
    bool tier_up,
    _PyInterpreterFrame *frame,
    bool requeue_if_in_flight,
    bool detach_entry,
    void *expected_entry,
    bool for_storm,
    bool is_self,
    bool allow_sync
) {
    RequestOrigin origin = origin_of_frame(frame);  // (addresses only, while an exception is set)
    PyObject *resumed_with = PyErr_GetRaisedException();
    PyObject *sync_cb = nullptr;
    int rc = 0;
    {
        RuntimeLockGuard guard;
        if (
            state->installed &&
            (expected_entry == nullptr || _Py_atomic_load_ptr_acquire(&code_state->entry) == expected_entry)
        ) {
            rc = enqueue_code_locked(
                state,
                code_state,
                code,
                tier_up,
                &origin,
                requeue_if_in_flight,
                is_self
            );
            if (
                rc == 0 &&
                tier_up &&
                detach_entry &&
                _Py_atomic_load_int_acquire(&code_state->tier_up_queued) != TIER_UP_IDLE
            ) {
                cs_detach_for_recompile_locked(code_state, for_storm);
            }
            if (rc == 0 && state->sync_callback != nullptr) {
                if (allow_sync && !tls_disabled && !sync_eval_event_pending()) {
                    sync_cb = Py_NewRef(state->sync_callback);
                }
                else {
                    _Py_atomic_store_int_release(&state->sync_pending, 1);
                }
            }
        }
        if ((rc < 0 || !state->installed) && revert_status >= 0) {
            cs_set_status(code_state, revert_status);
        }
        cs_refresh_fast(code_state);
    }
    origin_clear(&origin);
    if (rc < 0) {
        PyErr_Clear();
    }
    PyErr_SetRaisedException(resumed_with);
    if (sync_cb != nullptr) {
        return invoke_sync_callback(sync_cb);
    }
    return true;
}


bool
note_deopt(
    PyThreadState *tstate,
    RtState *state,
    CodeState *code_state,
    PyCodeObject *code,
    _PyInterpreterFrame *frame,
    uint32_t offset,
    bool allow_sync
) {
    void *observed_entry = _Py_atomic_load_ptr_acquire(&code_state->entry);
    uint64_t deopts = cs_bump(&code_state->deopts);
    cs_note_deopt_site(code_state, offset);

    uint64_t *dep_valid = static_cast<uint64_t *>(_Py_atomic_load_ptr_acquire(&code_state->active_dep_valid));
    bool dep_invalid = (dep_valid != nullptr && _Py_atomic_load_uint64_relaxed(dep_valid) == 0);

    uint64_t base = _Py_atomic_load_uint64_relaxed(&code_state->deopt_window_base);
    uint64_t delta = deopts > base ? (deopts - base) : 0;
    if (delta == 1) {
        PyTime_t now_ns = 0;
        if (PyTime_MonotonicRaw(&now_ns) == 0) {
            _Py_atomic_store_int64_relaxed(&code_state->deopt_window_start_ns, static_cast<int64_t>(now_ns));
        }
    }

    uint32_t storm_cnt = _Py_atomic_load_uint32_relaxed(&code_state->storm_recompiles);
    uint32_t shift = storm_cnt >= 8 ? (storm_cnt - 7 > 3 ? 3u : storm_cnt - 7) : 0u;
    if (!dep_invalid && !is_deopt_storm(delta, shift)) {
        return true;
    }

    if (state == nullptr) {
        state = find_active_state(tstate->interp);
        if (state == nullptr) {
            return true;
        }
    }

    if (!dep_invalid) {
        int64_t win_ns = _Py_atomic_load_int64_relaxed(&state->storm_window_ns);
        PyTime_t now_ns = 0;
        if (win_ns > 0 && PyTime_MonotonicRaw(&now_ns) == 0) {
            int64_t now = static_cast<int64_t>(now_ns);
            int64_t start = _Py_atomic_load_int64_relaxed(&code_state->deopt_window_start_ns);
            int64_t last_s = _Py_atomic_load_int64_relaxed(&code_state->last_storm_ns);
            if (start != 0 && (now - start) > win_ns) {
                // Rare deopts spread over longer than the rate window: not a storm; reset window.
                _Py_atomic_store_int64_relaxed(&code_state->deopt_window_start_ns, now);
                _Py_atomic_store_uint64_relaxed(&code_state->deopt_window_base, deopts);
                if (last_s != 0 && (now - last_s) > DEOPT_COOLDOWN_NS) {
                    _Py_atomic_store_uint32_relaxed(&code_state->storm_recompiles, 0);
                }
                return true;
            }
            if (last_s != 0 && (now - last_s) > DEOPT_COOLDOWN_NS) {
                _Py_atomic_store_uint32_relaxed(&code_state->storm_recompiles, 0);
            }
            _Py_atomic_store_int64_relaxed(&code_state->last_storm_ns, now);
        }
    }

    uint64_t detach_thresh = static_cast<uint64_t>(DEOPT_STORM / 2) << shift;
    bool should_detach = dep_invalid || delta >= detach_thresh;
    bool for_storm = !dep_invalid;

    // Lock-free dedup BEFORE allocating an origin weakref or taking RuntimeLockGuard:
    // if a tier-up/storm recompile is already queued or in flight, never allocate a weakref; only take the lock
    // once if a non-storm tier-up was queued without detaching and we now need to make the entry not-entrant.
    int qstate = _Py_atomic_load_int_acquire(&code_state->tier_up_queued);
    if (qstate != TIER_UP_IDLE) {
        if (!should_detach || observed_entry == nullptr) {
            return true;
        }
        RuntimeLockGuard guard;
        if (
            state->installed &&
            cs_status(code_state) == CODE_READY &&
            _Py_atomic_load_ptr_acquire(&code_state->entry) == observed_entry
        ) {
            int cur_q = _Py_atomic_load_int_acquire(&code_state->tier_up_queued);
            if (cur_q != TIER_UP_IDLE) {
                cs_detach_for_recompile_locked(code_state, for_storm);
                if (cur_q == TIER_UP_IN_FLIGHT) {
                    _Py_atomic_store_int_release(&code_state->tier_up_queued, TIER_UP_REQUEUE);
                }
            }
        }
        return true;
    }

    if (observed_entry == nullptr) {
        return true;
    }
    bool is_self = tls_self || (_Py_atomic_load_uint8_relaxed(&code_state->self_code) == 1);
    return enqueue_claimed(
        state,
        code_state,
        code,
        -1,
        true,
        frame,
        false,
        should_detach,
        observed_entry,
        for_storm,
        is_self,
        allow_sync
    );
}


// === Single-threaded fast-path head ===


static inline uintptr_t
compute_st_head(Py_ssize_t worker_count)
{
    if (worker_count <= 0) {
        return 0;
    }
    PyInterpreterState *interp = PyInterpreterState_Get();
    PyMutex_Lock(&interp->runtime->interpreters.mutex);
    Py_ssize_t n = 0;
    PyThreadState *head = interp->threads.head;
    for (PyThreadState *ts = head; ts != nullptr && n <= worker_count + 2; ts = ts->next) {
        n++;
    }
    PyMutex_Unlock(&interp->runtime->interpreters.mutex);
    return (n == 1 + worker_count) ? reinterpret_cast<uintptr_t>(head) : 0;
}


static PyObject *
py_refresh_st_head(PyObject *Py_UNUSED(module), PyObject *arg)
{
    Py_ssize_t worker_count = PyLong_AsSsize_t(arg);
    if (worker_count < 0 && PyErr_Occurred()) {
        return nullptr;
    }
    _Py_atomic_store_ssize_relaxed(&st_worker_count, worker_count);
    uintptr_t expected = compute_st_head(worker_count);
    _Py_atomic_store_uintptr_release(&st_expected_head, expected);
    _Py_atomic_store_uintptr_release(&st_head, expected);
    return PyBool_FromLong(expected != 0);
}
RT_METHOD(
    refresh_st_head,
    py_refresh_st_head,
    METH_O,
    PyDoc_STR("Snapshot interp->threads.head for lock-free single-threaded fast paths when no user threads exist.")
);


static PyObject *
py_set_workers_busy(PyObject *Py_UNUSED(module), PyObject *arg)
{
    int busy = PyObject_IsTrue(arg);
    if (busy < 0) {
        return nullptr;
    }
    if (busy) {
        _Py_atomic_store_uintptr_release(&st_head, 0);
        Py_RETURN_NONE;
    }
    Py_ssize_t wc = _Py_atomic_load_ssize_relaxed(&st_worker_count);
    uintptr_t val = (wc > 0) ? compute_st_head(wc) : 0;
    _Py_atomic_store_uintptr_release(&st_expected_head, val);
    _Py_atomic_store_uintptr_release(&st_head, val);
    Py_RETURN_NONE;
}
RT_METHOD(
    set_workers_busy,
    py_set_workers_busy,
    METH_O,
    PyDoc_STR("Disable/enable single-threaded fast-path head while compile workers are active.")
);


}  // namespace rt
