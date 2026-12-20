// HIR direct-entry helpers, lazy spliced-callee frame materialization / teardown / interpreter completion,
// frameless register-passing deopt stack, and FOR_ITER / SEND generator-ending helpers.

#include "python.hh"

#include <stdint.h>

#include <utility>
#include <vector>

#include "codestate.hh"
#include "eval.hh"
#include "registry.hh"
#include "rt.hh"
#include "virtpool.hh"

#include "internal/pycore_ceval.h"  // _PyEval_FrameClearAndPop, _PyEval_EvalFrameDefault


namespace rt {


// === Spliced-body deopt accounting (docs/79) ===


// hir: the body of a call spliced into its caller cannot go on in generated code (docs/79) - a guard inside it
// missed, or it came to an instruction the caller's code has no form for. The caller's code then gets the call's
// result another way - the call made after all, or the callee finished by the interpreter (below) - and goes on.
//
// Each such ending is counted as a leave of the caller's code is (paal_rt_resume_in_interpreter) - though the caller
// does not leave - at the CALL, where `caller`'s instr_ptr is: PAAL_DEOPT_STORM of them and the code is made again,
// the engine's policy naming the CALL, which is then a call.
void
hir_note_resume(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    CodeState *callee_state,
    uint32_t callee_offset)
{
    PyCodeObject *caller_code = _PyFrame_GetCode(caller);
    RtState *state = nullptr;
    CodeState *caller_state = hot_code_state(tstate, caller_code, &state);
    if (caller_state == nullptr || state == nullptr) {
        return;
    }
    uint32_t offset = static_cast<uint32_t>(
        (caller->instr_ptr - frame_bytecode(caller, caller_code)) * sizeof(_Py_CODEUNIT));
    note_deopt(tstate, state, caller_state, caller_code, caller, offset, false);
    if (
        callee_state != nullptr &&
        callee_state != caller_state &&
        callee_state->code != nullptr &&
        cs_status(callee_state) == CODE_READY
    ) {
        note_deopt(tstate, state, callee_state, callee_state->code, nullptr, callee_offset, false);
    }
}
RT_HELPER("hir_note_resume", hir_note_resume);


// === Lazy spliced-callee frame push / leave / finish ===


// Lazily materialize a spliced callee's physical frame on the thread's data stack before an un-inlined call-out
// (or before finishing a nested spliced chain). `values` holds `nlocals` stackrefs followed by `nstack` stackrefs;
// each non-null entry is duplicated via PyStackRef_FromPyObjectNew (or borrowed on the fast path). Links
// `frame->previous = prev`, makes `frame` current, and takes one Python recursion-depth slot. Returns nullptr
// with an exception set (RecursionError / MemoryError) on failure, leaving `tstate->current_frame` unchanged.
_PyInterpreterFrame *
hir_push_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *prev,
    PyObject *func,
    _PyStackRef *values,
    uint64_t shape
) {
    int nlocals = static_cast<int>(shape & 0xFFFF);
    int nstack = static_cast<int>((shape >> 16) & 0xFFFF);
    int offset = static_cast<int>((shape >> 32) & 0xFFFFFF);
    int take = static_cast<int>((shape >> 56) & 0x3F);
    bool has_virt = ((shape >> 62) & 1) != 0;
    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(reinterpret_cast<PyFunctionObject *>(func)->func_code);
    _PyInterpreterFrame *frame = nullptr;
    bool borrowed = false;
    VirtPool *pool = nullptr;
    int extra_idx = nlocals + nstack;
    int pushed_active = 0;

    if (
        !_Py_MakeRecCheck(tstate) &&
        tstate->py_recursion_remaining > 0 &&
        _PyThreadState_HasStackSpace(tstate, code->co_framesize)
    ) {
        borrowed = true;
        tstate->py_recursion_remaining--;
        PyObject **saved_top = tstate->datastack_top;
        frame = reinterpret_cast<_PyInterpreterFrame *>(saved_top);
        tstate->datastack_top = saved_top + code->co_framesize;
        frame->previous = prev;
        frame->f_funcobj = PyStackRef_FromPyObjectBorrow(func);
        frame->f_executable = PyStackRef_FromPyObjectBorrow(reinterpret_cast<PyObject *>(code));
        PyFunctionObject *func_obj = reinterpret_cast<PyFunctionObject *>(func);
        frame->f_builtins = func_obj->func_builtins;
        frame->f_globals = func_obj->func_globals;
        frame->f_locals = nullptr;
        frame->frame_obj = nullptr;
        if (reinterpret_cast<_PyThreadStateImpl *>(tstate)->tlbc_index == 0) {
            frame->instr_ptr = _PyCode_CODE(code) + offset / static_cast<int>(sizeof(_Py_CODEUNIT));
            frame->tlbc_index = 0;
        }
        else {
            _PyFrame_InitializeTLBC(tstate, frame, code);
            frame->instr_ptr = frame_bytecode(frame, code) + offset / static_cast<int>(sizeof(_Py_CODEUNIT));
        }
        frame->return_offset = 0;
        frame->owner = FRAME_OWNED_BY_THREAD;
        frame->visited = 0;
        if (!has_virt) {
            for (int i = 0; i < nlocals; i++) {
                _PyStackRef v = values[i];
                frame->localsplus[i] = PyStackRef_IsNullOrInt(v)
                    ? v
                    : PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
            }
        }
        else {
            for (int i = 0; i < nlocals; i++) {
                _PyStackRef v = values[i];
                if (PyStackRef_IsNullOrInt(v)) {
                    frame->localsplus[i] = v;
                }
                else if (is_virt_tag(v)) {
                    PyObject *vo = virt_alloc(
                        tstate,
                        pool,
                        frame,
                        values,
                        extra_idx,
                        v.bits,
                        true,
                        pushed_active
                    );
                    if (vo == nullptr) {
                        virt_rollback(pool, pushed_active);
                        tstate->datastack_top = saved_top;
                        tstate->py_recursion_remaining++;
                        return nullptr;
                    }
                    frame->localsplus[i] = (pool != nullptr)
                        ? PyStackRef_FromPyObjectBorrow(vo)
                        : PyStackRef_FromPyObjectSteal(vo);
                }
                else {
                    frame->localsplus[i] = PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
                }
            }
        }
        int zero_end = (code->co_nfreevars > 0 && frame->instr_ptr->op.code != COPY_FREE_VARS)
            ? (code->co_nlocalsplus - code->co_nfreevars)
            : code->co_nlocalsplus;
        for (int i = nlocals; i < zero_end; i++) {
            frame->localsplus[i] = PyStackRef_NULL;
        }
    }
    else {
        if (_Py_EnterRecursiveCallTstate(tstate, "")) {
            return nullptr;
        }
        if (enter_recursive_py(tstate)) {
            leave_recursive_py(tstate);
            return nullptr;
        }
        int argcount = code->co_argcount;
        _PyStackRef small_args[16];
        _PyStackRef *argbuf = small_args;
        if (argcount > 16) {
            argbuf = static_cast<_PyStackRef *>(PyMem_Malloc(sizeof(_PyStackRef) * static_cast<size_t>(argcount)));
            if (argbuf == nullptr) {
                leave_recursive_py(tstate);
                PyErr_NoMemory();
                return nullptr;
            }
        }
        for (int i = 0; i < argcount; i++) {
            _PyStackRef v = i < nlocals ? values[i] : PyStackRef_NULL;
            if (PyStackRef_IsNull(v)) {
                argbuf[i] = PyStackRef_None;
            }
            else if (PyStackRef_IsTaggedInt(v)) {
                argbuf[i] = v;
            }
            else if (is_virt_tag(v)) {
                PyObject *vo = virt_alloc(
                    tstate,
                    pool,
                    nullptr,
                    values,
                    extra_idx,
                    v.bits,
                    false,
                    pushed_active
                );
                if (vo == nullptr) {
                    for (int j = 0; j < i; j++) {
                        PyStackRef_CLOSE(argbuf[j]);
                    }
                    if (argbuf != small_args) {
                        PyMem_Free(argbuf);
                    }
                    leave_recursive_py(tstate);
                    return nullptr;
                }
                argbuf[i] = PyStackRef_FromPyObjectSteal(vo);
            }
            else {
                argbuf[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
            }
        }
        frame = _PyEvalFramePushAndInit(
            tstate, PyStackRef_FromPyObjectNew(func), nullptr, argbuf,
            static_cast<size_t>(argcount), nullptr, prev);
        if (argbuf != small_args) {
            PyMem_Free(argbuf);
        }
        if (frame == nullptr) {
            leave_recursive_py(tstate);
            return nullptr;
        }
        for (int i = 0; i < argcount; i++) {
            if (i >= nlocals || PyStackRef_IsNull(values[i])) {
                PyStackRef_CLEAR(frame->localsplus[i]);
            }
        }
        for (int i = argcount; i < nlocals; i++) {
            _PyStackRef v = values[i];
            if (PyStackRef_IsNullOrInt(v)) {
                frame->localsplus[i] = v;
            }
            else if (is_virt_tag(v)) {
                PyObject *vo = virt_alloc(
                    tstate,
                    pool,
                    nullptr,
                    values,
                    extra_idx,
                    v.bits,
                    false,
                    pushed_active
                );
                if (vo == nullptr) {
                    frame->stackpointer = frame->localsplus + code->co_nlocalsplus;
                    clear_and_pop_frame(tstate, frame);
                    leave_recursive_py(tstate);
                    return nullptr;
                }
                frame->localsplus[i] = PyStackRef_FromPyObjectSteal(vo);
            }
            else {
                frame->localsplus[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
            }
        }
    }

    _PyStackRef *stack = frame->localsplus + code->co_nlocalsplus;
    int borrow_end = borrowed ? (nstack - take) : 0;
    for (int i = 0; i < borrow_end; i++) {
        _PyStackRef v = values[nlocals + i];
        if (PyStackRef_IsNullOrInt(v)) {
            stack[i] = v;
        }
        else if (is_virt_tag(v)) {
            PyObject *vo = virt_alloc(
                tstate,
                pool,
                frame,
                values,
                extra_idx,
                v.bits,
                true,
                pushed_active
            );
            if (vo == nullptr) {
                virt_rollback(pool, pushed_active);
                tstate->datastack_top = reinterpret_cast<PyObject **>(frame);
                tstate->py_recursion_remaining++;
                return nullptr;
            }
            stack[i] = (pool != nullptr) ? PyStackRef_FromPyObjectBorrow(vo) : PyStackRef_FromPyObjectSteal(vo);
        }
        else {
            stack[i] = PyStackRef_FromPyObjectBorrow(PyStackRef_AsPyObjectBorrow(v));
        }
    }
    for (int i = borrow_end; i < nstack; i++) {
        _PyStackRef v = values[nlocals + i];
        if (PyStackRef_IsNullOrInt(v)) {
            stack[i] = v;
        }
        else if (is_virt_tag(v)) {
            PyObject *vo = virt_alloc(
                tstate,
                pool,
                nullptr,
                values,
                extra_idx,
                v.bits,
                false,
                pushed_active
            );
            if (vo == nullptr) {
                for (int j = borrow_end; j < i; j++) {
                    PyStackRef_XCLOSE(stack[j]);
                }
                if (borrowed) {
                    virt_rollback(pool, pushed_active);
                    tstate->datastack_top = reinterpret_cast<PyObject **>(frame);
                    tstate->py_recursion_remaining++;
                }
                else {
                    frame->stackpointer = stack;
                    clear_and_pop_frame(tstate, frame);
                    leave_recursive_py(tstate);
                }
                return nullptr;
            }
            stack[i] = PyStackRef_FromPyObjectSteal(vo);
        }
        else {
            stack[i] = PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
        }
    }
    frame->stackpointer = stack + nstack;
    if (!borrowed) {
        frame->instr_ptr = frame_bytecode(frame, code) + offset / static_cast<int>(sizeof(_Py_CODEUNIT));
    }
    if (code->co_nfreevars > 0 && frame->instr_ptr->op.code != COPY_FREE_VARS) {
        PyObject *closure = reinterpret_cast<PyFunctionObject *>(func)->func_closure;
        int first = code->co_nlocalsplus - code->co_nfreevars;
        for (int i = 0; i < code->co_nfreevars; i++) {
            PyObject *cell = PyTuple_GET_ITEM(closure, i);
            frame->localsplus[first + i] = borrowed
                ? PyStackRef_FromPyObjectBorrow(cell)
                : PyStackRef_FromPyObjectNew(cell);
        }
    }
    frame->previous = prev;
    tstate->current_frame = frame;
    return frame;
}
RT_HELPER("hir_push_callee", hir_push_callee);


// Fast-path teardown of a lazily materialized callee frame chain (`callee` down to `caller`, exclusive) after an
// un-inlined call-out succeeded. `flags`: bit 0 = check eval_breaker against `entry_breaker`; bit 1 = check
// `caller->frame_obj`; bit 2 = recycle pooled virtuals. Returns 0 if every check passed and every callee frame was
// popped; returns 1 (leaving the chain pushed and current) if any frame object was created or the eval breaker moved.
int
hir_leave_callee(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    uintptr_t entry_breaker,
    int flags
) {
    if ((flags & 2) && caller->frame_obj != nullptr) {
        return 1;
    }
    int depth = 0;
    _PyInterpreterFrame *outermost = callee;
    for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
        if (f->frame_obj != nullptr) {
            return 1;
        }
        outermost = f;
        depth++;
    }
    if ((flags & 1) && _Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) != entry_breaker) {
        return 1;
    }
    VirtPool *pool = ((flags & 4) && tls_virt_pool != nullptr && tls_virt_pool->tstate == tstate)
        ? tls_virt_pool : nullptr;
    PyObject **chunk_data = tstate->datastack_chunk->data;
    // Fast single-shot pop when all frames in the chain live inside the current datastack chunk (99.999% of calls).
    bool same_chunk = (
        reinterpret_cast<PyObject **>(outermost) > chunk_data &&
        reinterpret_cast<PyObject **>(callee) >= reinterpret_cast<PyObject **>(outermost) &&
        reinterpret_cast<PyObject **>(callee) < tstate->datastack_top
    );
    if (same_chunk) {
        if (__builtin_expect(tstate->last_profiled_frame != nullptr, 0)) {
            for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
                _PyThreadState_UpdateLastProfiledFrame(tstate, f, f->previous);
            }
        }
        if (pool != nullptr && !pool->active_empty()) {
            for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
                virt_recycle_frame(pool, f);
            }
        }
        tstate->py_recursion_remaining += depth;
        tstate->current_frame = caller;
        tstate->datastack_top = reinterpret_cast<PyObject **>(outermost);
        return 0;
    }
    _PyInterpreterFrame *f = callee;
    while (f != caller) {
        _PyInterpreterFrame *prev = f->previous;
        leave_recursive_py(tstate);
        tstate->current_frame = prev;
        if (reinterpret_cast<PyObject **>(f) > tstate->datastack_chunk->data) {
            _PyThreadState_UpdateLastProfiledFrame(tstate, f, prev);
            tstate->datastack_top = reinterpret_cast<PyObject **>(f);
        }
        else {
            clear_and_pop_frame(tstate, f);
        }
        if (pool != nullptr) {
            virt_recycle_frame(pool, f);
        }
        f = prev;
    }
    return 0;
}
RT_HELPER("hir_leave_callee", hir_leave_callee);


// Cold-path completion of a lazily materialized callee frame chain (`callee` down to `caller`, exclusive) in the
// interpreter: after a call-out raised (`result == nullptr`), after a frame object / eval-breaker event (`result !=
// nullptr`; `PAAL_HIR_NO_RESULT` when the instruction pushes nothing), or when finishing a nested guard miss.
static PyObject *const HIR_NO_RESULT = reinterpret_cast<PyObject *>(1);
static constexpr int64_t HIR_DISCARD_RESULT = static_cast<int64_t>(1) << 29;
static constexpr int64_t HIR_PUSH_NULL = static_cast<int64_t>(1) << 30;
static constexpr int64_t HIR_OFFSET_MASK = HIR_DISCARD_RESULT - 1;


void
hir_own_pushed(
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee
) {
    // Upgrade any borrowed fast-push slots to owned heap-safe stackrefs so JIT drops can be released before running.
    for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
        f->f_funcobj = PyStackRef_MakeHeapSafe(f->f_funcobj);
        f->f_executable = PyStackRef_MakeHeapSafe(f->f_executable);
        PyCodeObject *fcode = _PyFrame_GetCode(f);
        for (int i = 0; i < fcode->co_nlocalsplus; i++) {
            if (!PyStackRef_IsNullOrInt(f->localsplus[i])) {
                f->localsplus[i] = PyStackRef_MakeHeapSafe(f->localsplus[i]);
            }
        }
        _PyStackRef *stk = f->localsplus + fcode->co_nlocalsplus;
        for (_PyStackRef *p = stk; p < f->stackpointer; p++) {
            if (!PyStackRef_IsNullOrInt(*p)) {
                *p = PyStackRef_MakeHeapSafe(*p);
            }
        }
    }
    // Release pool's ownership of any virtual dicts/tuples lent to these frames (the frames now own them).
    VirtPool *pool = tls_virt_pool;
    if (pool != nullptr && !pool->active_empty()) {
        for (_PyInterpreterFrame *f = callee; f != caller; f = f->previous) {
            while (!pool->active_empty() && pool->active_back().frame == f) {
                PyObject *obj = pool->active_back().obj;
                pool->active_pop();
                Py_DECREF(obj);
            }
        }
    }
}
RT_HELPER("hir_own_pushed", hir_own_pushed);


PyObject *
hir_finish_pushed(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller,
    _PyInterpreterFrame *callee,
    PyObject *result,
    int pops,
    const int64_t *next_offsets,
    int flags
) {
    hir_own_pushed(caller, callee);
    int stride = (flags & 2) ? 2 : 1;
    if (result != nullptr) {
        if (pops > 0) {
            _PyStackRef *base = callee->stackpointer - pops;
            for (int i = pops - 1; i >= 0; i--) {
                _PyStackRef tmp = base[i];
                base[i] = PyStackRef_NULL;
                PyStackRef_XCLOSE(tmp);
            }
            callee->stackpointer = base;
        }
        if (result != HIR_NO_RESULT) {
            *callee->stackpointer++ = PyStackRef_FromPyObjectSteal(result);
        }
        if (
            (flags & 1) &&
            (_Py_atomic_load_uintptr_relaxed(&tstate->eval_breaker) & _PY_EVAL_EVENTS_MASK)
        ) {
            if (_Py_HandlePending(tstate) != 0) {
                result = nullptr;
            }
        }
        if (result != nullptr && next_offsets[0] >= 0) {
            int64_t raw = next_offsets[0];
            if (raw & HIR_PUSH_NULL) {
                *callee->stackpointer++ = PyStackRef_NULL;
            }
            int off = static_cast<int>(raw & HIR_OFFSET_MASK);
            PyCodeObject *code = _PyFrame_GetCode(callee);
            callee->instr_ptr = frame_bytecode(callee, code) + off / static_cast<int>(sizeof(_Py_CODEUNIT));
        }
    }
    int level = 0;
    _PyInterpreterFrame *f = callee;
    while (f != caller) {
        _PyInterpreterFrame *prev = f->previous;
        ptrdiff_t off_idx = static_cast<ptrdiff_t>(level) * stride;
        int64_t raw = next_offsets[off_idx];
        PyObject *ctor_inst = (flags & 2) ? reinterpret_cast<PyObject *>(next_offsets[off_idx + 1]) : nullptr;
        if (level > 0 && result != nullptr) {
            if (raw & HIR_DISCARD_RESULT) {
                Py_DECREF(result);
            }
            else {
                *f->stackpointer++ = PyStackRef_FromPyObjectSteal(result);
                if (raw & HIR_PUSH_NULL) {
                    *f->stackpointer++ = PyStackRef_NULL;
                }
            }
            int off = static_cast<int>(raw & HIR_OFFSET_MASK);
            PyCodeObject *code = _PyFrame_GetCode(f);
            f->instr_ptr = frame_bytecode(f, code) + off / static_cast<int>(sizeof(_Py_CODEUNIT));
        }
        if (!frame_ensure_thread_bytecode(tstate, f)) {
            if (result != nullptr && result != HIR_NO_RESULT) {
                Py_DECREF(result);
            }
            result = nullptr;
        }
        leave_recursive_py(tstate);
        tstate->current_frame = prev;
        result = _PyEval_EvalFrameDefault(tstate, f, result == nullptr ? 1 : 0);
        if (ctor_inst != nullptr) {
            if (result != nullptr) {
                if (result != Py_None) {
                    PyErr_Format(
                        PyExc_TypeError, "__init__() should return None, not '%.200s'", Py_TYPE(result)->tp_name);
                    Py_DECREF(result);
                    Py_DECREF(ctor_inst);
                    result = nullptr;
                }
                else {
                    Py_DECREF(result);
                    result = ctor_inst;
                }
            }
            else {
                Py_DECREF(ctor_inst);
            }
        }
        f = prev;
        level++;
    }
    return result;
}
RT_HELPER("hir_finish_pushed", hir_finish_pushed);


// === Frameless register-passing lazy deopt stack ===


// Cold-path lazy frame materialization stack for frameless register-passing entries (`fast_frameless_entry`).
// Untouched on the hot path; only pushed when a frameless function deopts, raises, or triggers a non-quiet Release
// finalizer, then popped & evaluated by `hir_frameless_finish` on the outermost framed caller.
struct SavedFrameless {
    PyObject *func = nullptr;
    uint64_t shape = 0;
    int64_t next_offset = 0;
    _PyStackRef pending_drop = PyStackRef_NULL;
    bool is_leaf = false;
    std::vector<_PyStackRef> slots;
};

static thread_local std::vector<SavedFrameless> tls_frameless_deopt;


void
hir_frameless_push_deopt(
    PyThreadState *Py_UNUSED(tstate),
    PyObject *func,
    _PyStackRef *vals,
    uint64_t shape,
    int64_t next_offset,
    _PyStackRef pending_drop
) {
    bool is_leaf = ((shape >> 63) & 1) != 0;
    uint64_t push_shape = shape & ~(static_cast<uint64_t>(1) << 63);
    int nlocals = static_cast<int>(push_shape & 0xFFFF);
    int nstack = static_cast<int>((push_shape >> 16) & 0xFFFF);
    int total = nlocals + nstack;
    SavedFrameless sf;
    sf.func = Py_NewRef(func);
    sf.shape = push_shape;
    sf.next_offset = next_offset;
    sf.pending_drop = pending_drop;
    sf.is_leaf = is_leaf;
    sf.slots.resize(static_cast<size_t>(total));
    for (int i = 0; i < total; i++) {
        _PyStackRef v = vals[i];
        sf.slots[static_cast<size_t>(i)] = PyStackRef_IsNullOrInt(v)
            ? v
            : PyStackRef_FromPyObjectNew(PyStackRef_AsPyObjectBorrow(v));
    }
    tls_frameless_deopt.push_back(std::move(sf));
}
RT_HELPER("hir_frameless_push_deopt", hir_frameless_push_deopt);


PyObject *
hir_frameless_finish(
    PyThreadState *tstate,
    _PyInterpreterFrame *caller
) {
    size_t n_all = tls_frameless_deopt.size();
    size_t leaf_idx = n_all;
    while (leaf_idx > 0) {
        leaf_idx--;
        if (tls_frameless_deopt[leaf_idx].is_leaf) {
            break;
        }
    }
    size_t count = n_all - leaf_idx;
    std::vector<SavedFrameless> chain;
    chain.reserve(count);
    for (size_t i = leaf_idx; i < n_all; i++) {
        chain.push_back(std::move(tls_frameless_deopt[i]));
    }
    tls_frameless_deopt.resize(leaf_idx);

    bool throw_leaf = (count > 0 && chain[0].next_offset == -2);
    PyObject *saved_exc = throw_leaf ? PyErr_GetRaisedException() : nullptr;
    _PyInterpreterFrame *prev = caller;
    std::vector<int64_t> next_offs;
    next_offs.reserve(count);
    bool push_failed = false;
    for (size_t k = count; k-- > 0;) {
        auto &sf = chain[k];
        _PyInterpreterFrame *f = hir_push_callee(tstate, prev, sf.func, sf.slots.data(), sf.shape);
        if (f == nullptr) {
            push_failed = true;
            break;
        }
        prev = f;
        next_offs.push_back((k == 0 && throw_leaf) ? -1 : sf.next_offset);
    }
    for (size_t i = 0, j = next_offs.size(); i + 1 < j; i++, j--) {
        int64_t tmp = next_offs[i];
        next_offs[i] = next_offs[j - 1];
        next_offs[j - 1] = tmp;
    }
    if (!push_failed && prev != caller) {
        hir_own_pushed(caller, prev);
    }
    _PyStackRef leaf_drop = count > 0 ? chain[0].pending_drop : PyStackRef_NULL;
    if (count > 0) {
        chain[0].pending_drop = PyStackRef_NULL;
    }
    for (auto &sf : chain) {
        for (auto &sr : sf.slots) {
            PyStackRef_XCLOSE(sr);
        }
        Py_DECREF(sf.func);
    }
    if (push_failed) {
        Py_XDECREF(saved_exc);
        PyStackRef_XCLOSE(leaf_drop);
        if (prev != caller) {
            hir_own_pushed(caller, prev);
            return hir_finish_pushed(tstate, caller, prev, nullptr, 0, next_offs.data(), 0);
        }
        return nullptr;
    }
    if (throw_leaf) {
        PyErr_SetRaisedException(saved_exc);
        PyStackRef_XCLOSE(leaf_drop);
        return hir_finish_pushed(tstate, caller, prev, nullptr, 0, next_offs.data(), 0);
    }
    if (!PyStackRef_IsNull(leaf_drop)) {
        PyStackRef_XCLOSE(leaf_drop);
    }
    if (count > 0 && chain[0].next_offset == -1 && prev != caller) {
        // Real guard-miss deopt in leaf frameless code: note deopt site & trigger storm recompilation
        // identically to paal_rt_resume_in_interpreter so the leaf despecializes instead of looping.
        PyCodeObject *leaf_code = _PyFrame_GetCode(prev);
        RtState *state = static_cast<RtState *>(_Py_atomic_load_ptr_acquire(&hot_state));
        if (state != nullptr) {
            CodeState *leaf_cs = find_code_state(state, leaf_code);
            if (leaf_cs != nullptr && !is_periodic_handover(tstate, leaf_cs, leaf_code, prev)) {
                uint32_t offset = static_cast<uint32_t>(
                    (prev->instr_ptr - frame_bytecode(prev, leaf_code)) * sizeof(_Py_CODEUNIT));
                note_deopt(tstate, state, leaf_cs, leaf_code, prev, offset, false);
            }
        }
    }
    return hir_finish_pushed(tstate, caller, prev, HIR_NO_RESULT, 0, next_offs.data(), 0);
}
RT_HELPER("hir_frameless_finish", hir_frameless_finish);


// === Direct entries & generator / send ending helpers (docs/80) ===


static PyObject *
hir_direct_deopt(PyThreadState *tstate, _PyInterpreterFrame *frame, CodeState *code_state)
{
    return resume_in_interpreter(tstate, frame, code_state);
}
RT_HELPER("hir_direct_deopt", hir_direct_deopt);


static void
hir_direct_leave(PyThreadState *tstate, _PyInterpreterFrame *frame)
{
    clear_and_pop_frame(tstate, frame);
}
RT_HELPER("hir_direct_leave", hir_direct_leave);


// hir's FOR_ITER stub (lowering.entries) resumed a generator's compiled code, and it came back with anything but
// a yield: `result` is what it returned - the generator's end -, NULL - it raised -, or the sentinel - its code
// handed the frame to the interpreter, which finishes the resume.
static PyObject *
hir_gen_ended(PyThreadState *tstate, PyGenObject *gen, CodeState *code_state, PyObject *result)
{
    _PyInterpreterFrame *frame = &gen->gi_iframe;
    if (result == deopt_sentinel()) {
        result = resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        _PyEval_FrameClearAndPop(tstate, frame);  // (a generator's frame: CPython's own clear_gen_frame)
    }
    if (
        result == nullptr ||
        reinterpret_cast<_PyThreadStateImpl *>(tstate)->generator_return_kind == _PyThreadStateImpl::GENERATOR_YIELD
    ) {
        return result;
    }
    Py_DECREF(result);
    return nullptr;
}
RT_HELPER("hir_gen_ended", hir_gen_ended);


// hir's SEND stub (lowering.entries) resumed a generator's compiled code and it returned, raised, or deopted:
// finish as gen_resume does (0: yielded *out, 1: returned *out, -1: raised).
static int
hir_send_ended(
    PyThreadState *tstate,
    PyGenObject *gen,
    CodeState *code_state,
    PyObject *result,
    PyObject **out
) {
    _PyInterpreterFrame *frame = &gen->gi_iframe;
    if (result == deopt_sentinel()) {
        result = resume_in_interpreter(tstate, frame, code_state);
    }
    else {
        tstate->current_frame = frame->previous;
        _PyEval_FrameClearAndPop(tstate, frame);
    }
    *out = result;
    if (result == nullptr) {
        return -1;
    }
    return reinterpret_cast<_PyThreadStateImpl *>(tstate)->generator_return_kind == _PyThreadStateImpl::GENERATOR_YIELD
        ? 0 : 1;
}
RT_HELPER("hir_send_ended", hir_send_ended);


}  // namespace rt
