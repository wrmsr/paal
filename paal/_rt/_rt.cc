#define Py_BUILD_CORE_MODULE
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include "internal/pycore_interpframe.h"

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include <sys/mman.h>
#include <unistd.h>


#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif


typedef enum {
    PAAL_CODE_COUNTING = 0,
    PAAL_CODE_QUEUED = 1,
    PAAL_CODE_DISABLED = 2,
    PAAL_CODE_FAILED = 3,
    PAAL_CODE_READY = 4,
} PaalCodeStatus;


typedef struct {
    PyCodeObject *code;
    uint64_t counter;
    PaalCodeStatus status;
    PyObject *failure_reason;
    void *entry;
    PyObject *code_mem;
    PyObject *metadata;
    uint64_t native_calls;
} PaalCodeState;


typedef PyObject *(*PaalJitEntry)(PyThreadState *, _PyInterpreterFrame *, void *);


typedef struct PaalRtState {
    int installed;
    PyInterpreterState *interp;
    _PyFrameEvalFunction previous_eval_frame;
    PaalCodeState **code_states;
    Py_ssize_t code_states_len;
    Py_ssize_t code_states_cap;
    PyCodeObject **compile_queue;
    Py_ssize_t compile_queue_head;
    Py_ssize_t compile_queue_len;
    Py_ssize_t compile_queue_cap;
    uint64_t threshold;
    PyTypeObject *code_memory_type;
    PaalRtState *next_active;
} PaalRtState;


typedef struct {
    PyObject_HEAD
    void *addr;
    size_t size;
    size_t map_size;
    int executable;
} PaalCodeMemory;


static PyThread_type_lock paal_rt_lock = nullptr;
static PaalRtState *paal_rt_active_states = nullptr;
static Py_tss_t paal_rt_thread_disabled_key = {};


static int
paal_rt_is_thread_disabled()
{
    return PyThread_tss_get(&paal_rt_thread_disabled_key) != nullptr;
}


static void
paal_rt_lock_runtime()
{
    PyThread_acquire_lock(paal_rt_lock, WAIT_LOCK);
}


static void
paal_rt_unlock_runtime()
{
    PyThread_release_lock(paal_rt_lock);
}


static PaalRtState *
paal_rt_find_active_state(PyInterpreterState *interp)
{
    PaalRtState *state = paal_rt_active_states;
    while (state != nullptr) {
        if (state->installed && state->interp == interp) {
            return state;
        }
        state = state->next_active;
    }

    return nullptr;
}


static PaalCodeState *
paal_rt_find_code_state(PaalRtState *state, PyCodeObject *code)
{
    for (Py_ssize_t i = 0; i < state->code_states_len; i++) {
        PaalCodeState *code_state = state->code_states[i];
        if (code_state->code == code) {
            return code_state;
        }
    }

    return nullptr;
}


static PaalCodeState *
paal_rt_get_or_create_code_state(PaalRtState *state, PyCodeObject *code)
{
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    if (code_state != nullptr) {
        return code_state;
    }

    if (state->code_states_len == state->code_states_cap) {
        Py_ssize_t new_cap = state->code_states_cap == 0 ? 16 : state->code_states_cap * 2;
        PaalCodeState **new_code_states = static_cast<PaalCodeState **>(PyMem_RawRealloc(
            state->code_states,
            static_cast<size_t>(new_cap) * sizeof(*new_code_states)
        ));
        if (new_code_states == nullptr) {
            PyErr_NoMemory();
            return nullptr;
        }

        state->code_states = new_code_states;
        state->code_states_cap = new_cap;
    }

    code_state = static_cast<PaalCodeState *>(PyMem_RawMalloc(sizeof(*code_state)));
    if (code_state == nullptr) {
        PyErr_NoMemory();
        return nullptr;
    }

    Py_INCREF(code);
    code_state->code = code;
    code_state->counter = 0;
    code_state->status = PAAL_CODE_COUNTING;
    code_state->failure_reason = nullptr;
    code_state->entry = nullptr;
    code_state->code_mem = nullptr;
    code_state->metadata = nullptr;
    code_state->native_calls = 0;
    state->code_states[state->code_states_len++] = code_state;

    return code_state;
}


static int
paal_rt_enqueue_code_locked(PaalRtState *state, PyCodeObject *code)
{
    if (state->compile_queue_len == state->compile_queue_cap) {
        Py_ssize_t new_cap = state->compile_queue_cap == 0 ? 16 : state->compile_queue_cap * 2;
        PyCodeObject **new_compile_queue = static_cast<PyCodeObject **>(PyMem_RawMalloc(
            static_cast<size_t>(new_cap) * sizeof(*new_compile_queue)
        ));
        if (new_compile_queue == nullptr) {
            PyErr_NoMemory();
            return -1;
        }

        for (Py_ssize_t i = 0; i < state->compile_queue_len; i++) {
            Py_ssize_t old_index = state->compile_queue_head + i;
            if (old_index >= state->compile_queue_cap) {
                old_index -= state->compile_queue_cap;
            }
            new_compile_queue[i] = state->compile_queue[old_index];
        }

        PyMem_RawFree(state->compile_queue);
        state->compile_queue = new_compile_queue;
        state->compile_queue_head = 0;
        state->compile_queue_cap = new_cap;
    }

    Py_ssize_t index = state->compile_queue_head + state->compile_queue_len;
    if (index >= state->compile_queue_cap) {
        index -= state->compile_queue_cap;
    }

    Py_INCREF(code);
    state->compile_queue[index] = code;
    state->compile_queue_len++;
    return 0;
}


static PyCodeObject *
paal_rt_take_compile_request_locked(PaalRtState *state)
{
    if (state->compile_queue_len == 0) {
        return nullptr;
    }

    PyCodeObject *code = state->compile_queue[state->compile_queue_head];
    state->compile_queue[state->compile_queue_head] = nullptr;
    state->compile_queue_head++;
    if (state->compile_queue_head == state->compile_queue_cap) {
        state->compile_queue_head = 0;
    }
    state->compile_queue_len--;

    if (state->compile_queue_len == 0) {
        state->compile_queue_head = 0;
    }

    return code;
}


static void
paal_rt_release_compile_queue(PaalRtState *state)
{
    for (Py_ssize_t i = 0; i < state->compile_queue_len; i++) {
        Py_ssize_t index = state->compile_queue_head + i;
        if (index >= state->compile_queue_cap) {
            index -= state->compile_queue_cap;
        }
        Py_CLEAR(state->compile_queue[index]);
    }

    PyMem_RawFree(state->compile_queue);
    state->compile_queue = nullptr;
    state->compile_queue_head = 0;
    state->compile_queue_len = 0;
    state->compile_queue_cap = 0;
}


static void
paal_rt_release_code_state(PaalCodeState *code_state)
{
    Py_CLEAR(code_state->code);
    Py_CLEAR(code_state->failure_reason);
    Py_CLEAR(code_state->code_mem);
    Py_CLEAR(code_state->metadata);
    PyMem_RawFree(code_state);
}


static void
paal_rt_release_code_states(PaalRtState *state)
{
    for (Py_ssize_t i = 0; i < state->code_states_len; i++) {
        paal_rt_release_code_state(state->code_states[i]);
    }

    PyMem_RawFree(state->code_states);
    state->code_states = nullptr;
    state->code_states_len = 0;
    state->code_states_cap = 0;
}


static const char *
paal_rt_code_status_name(PaalCodeStatus status)
{
    switch (status) {
        case PAAL_CODE_COUNTING:
            return "COUNTING";
        case PAAL_CODE_QUEUED:
            return "QUEUED";
        case PAAL_CODE_DISABLED:
            return "DISABLED";
        case PAAL_CODE_FAILED:
            return "FAILED";
        case PAAL_CODE_READY:
            return "READY";
    }

    return "UNKNOWN";
}


static PyObject *
paal_eval_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, int throwflag)
{
    PaalJitEntry entry = nullptr;
    PaalCodeState *entry_code_state = nullptr;

    if (paal_rt_lock != nullptr && !paal_rt_is_thread_disabled()) {
        paal_rt_lock_runtime();

        PaalRtState *state = paal_rt_find_active_state(tstate->interp);
        if (state != nullptr) {
            PyCodeObject *code = _PyFrame_GetCode(frame);
            PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
            if (code_state == nullptr) {
                paal_rt_unlock_runtime();
                return nullptr;
            }

            if (code_state->status == PAAL_CODE_READY) {
                entry = reinterpret_cast<PaalJitEntry>(code_state->entry);
                if (entry != nullptr) {
                    entry_code_state = code_state;
                    code_state->native_calls++;
                }
            }
            else if (code_state->status == PAAL_CODE_COUNTING) {
                code_state->counter++;
                if (code_state->counter >= state->threshold) {
                    code_state->status = PAAL_CODE_QUEUED;
                    if (paal_rt_enqueue_code_locked(state, code) < 0) {
                        paal_rt_unlock_runtime();
                        return nullptr;
                    }
                }
            }
        }

        paal_rt_unlock_runtime();
    }

    if (entry != nullptr) {
        return entry(tstate, frame, entry_code_state);
    }

    return _PyEval_EvalFrameDefault(tstate, frame, throwflag);
}


static PaalRtState *
paal_rt_get_state(PyObject *module)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        PyErr_SetString(PyExc_RuntimeError, "paal._rt module state is unavailable");
        return nullptr;
    }

    return state;
}


static long
paal_rt_page_size()
{
    long page_size = sysconf(_SC_PAGESIZE);
    if (page_size <= 0) {
        return 4096;
    }

    return page_size;
}


static int
paal_rt_flush_icache(void *addr, size_t size)
{
    if (size == 0) {
        return 0;
    }

    char *start = static_cast<char *>(addr);
    char *end = start + size;
    __builtin___clear_cache(start, end);
    return 0;
}


static PyObject *
paal_code_memory_new(PyTypeObject *type, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        const_cast<char *>("size"),
        nullptr,
    };
    unsigned long long requested_size = 0;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "K:CodeMemory", kwlist, &requested_size)) {
        return nullptr;
    }
    if (requested_size == 0) {
        PyErr_SetString(PyExc_ValueError, "CodeMemory size must be positive");
        return nullptr;
    }

    long page_size = paal_rt_page_size();
    size_t size = static_cast<size_t>(requested_size);
    size_t map_size = (size + static_cast<size_t>(page_size) - 1) & ~(static_cast<size_t>(page_size) - 1);

    void *addr = mmap(
        nullptr,
        map_size,
        PROT_READ | PROT_WRITE,
        MAP_PRIVATE | MAP_ANONYMOUS,
        -1,
        0
    );
    if (addr == MAP_FAILED) {
        return PyErr_SetFromErrno(PyExc_OSError);
    }

    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(type->tp_alloc(type, 0));
    if (self == nullptr) {
        munmap(addr, map_size);
        return nullptr;
    }

    self->addr = addr;
    self->size = size;
    self->map_size = map_size;
    self->executable = 0;
    return reinterpret_cast<PyObject *>(self);
}


static void
paal_code_memory_dealloc(PyObject *obj)
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (self->addr != nullptr) {
        munmap(self->addr, self->map_size);
        self->addr = nullptr;
    }

    Py_TYPE(obj)->tp_free(obj);
}


static PyObject *
paal_code_memory_write(PyObject *obj, PyObject *args)
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    Py_ssize_t offset = 0;
    Py_buffer data;
    if (!PyArg_ParseTuple(args, "ny*:write", &offset, &data)) {
        return nullptr;
    }

    if (self->executable) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_RuntimeError, "cannot write to executable CodeMemory");
        return nullptr;
    }
    if (
        offset < 0 ||
        static_cast<size_t>(offset) > self->size ||
        static_cast<size_t>(data.len) > self->size - static_cast<size_t>(offset)
    ) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_ValueError, "write exceeds CodeMemory bounds");
        return nullptr;
    }

    memcpy(
        static_cast<char *>(self->addr) + offset,
        data.buf,
        static_cast<size_t>(data.len)
    );
    PyBuffer_Release(&data);
    Py_RETURN_NONE;
}


static PyObject *
paal_code_memory_make_executable(PyObject *obj, PyObject *Py_UNUSED(args))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (!self->executable) {
        if (mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC) != 0) {
            return PyErr_SetFromErrno(PyExc_OSError);
        }
        if (paal_rt_flush_icache(self->addr, self->size) < 0) {
            return nullptr;
        }
        self->executable = 1;
    }

    Py_RETURN_NONE;
}


static PyObject *
paal_code_memory_get_addr(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    return PyLong_FromUnsignedLongLong(
        static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(self->addr))
    );
}


static PyObject *
paal_code_memory_get_size(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    return PyLong_FromSize_t(self->size);
}


static PyObject *
paal_code_memory_get_executable(PyObject *obj, void *Py_UNUSED(closure))
{
    PaalCodeMemory *self = reinterpret_cast<PaalCodeMemory *>(obj);
    if (self->executable) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static PyMethodDef paal_code_memory_methods[] = {
    {
        "write",
        paal_code_memory_write,
        METH_VARARGS,
        PyDoc_STR("Write bytes into this code-memory allocation."),
    },
    {
        "make_executable",
        paal_code_memory_make_executable,
        METH_NOARGS,
        PyDoc_STR("Protect this code-memory allocation as executable."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static PyGetSetDef paal_code_memory_getsets[] = {
    {
        const_cast<char *>("addr"),
        paal_code_memory_get_addr,
        nullptr,
        const_cast<char *>("Base address as an integer."),
        nullptr,
    },
    {
        const_cast<char *>("size"),
        paal_code_memory_get_size,
        nullptr,
        const_cast<char *>("Requested allocation size."),
        nullptr,
    },
    {
        const_cast<char *>("executable"),
        paal_code_memory_get_executable,
        nullptr,
        const_cast<char *>("Whether the allocation has been made executable."),
        nullptr,
    },
    {nullptr, nullptr, nullptr, nullptr, nullptr},
};


static PyType_Slot paal_code_memory_slots[] = {
    {
        .slot = Py_tp_new,
        .pfunc = reinterpret_cast<void *>(paal_code_memory_new),
    },
    {
        .slot = Py_tp_dealloc,
        .pfunc = reinterpret_cast<void *>(paal_code_memory_dealloc),
    },
    {
        .slot = Py_tp_methods,
        .pfunc = paal_code_memory_methods,
    },
    {
        .slot = Py_tp_getset,
        .pfunc = paal_code_memory_getsets,
    },
    {
        .slot = 0,
        .pfunc = nullptr,
    },
};


static PyType_Spec paal_code_memory_spec = {
    .name = "paal._rt.CodeMemory",
    .basicsize = sizeof(PaalCodeMemory),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = paal_code_memory_slots,
};


static const char *
paal_rt_platform()
{
#if defined(__APPLE__) && defined(__MACH__)
    return "darwin";
#elif defined(__linux__)
    return "linux";
#else
    return "unknown";
#endif
}


static const char *
paal_rt_machine()
{
#if defined(__aarch64__) || defined(_M_ARM64)
    return "arm64";
#elif defined(__x86_64__) || defined(_M_X64)
    return "amd64";
#else
    return "unknown";
#endif
}


static bool
paal_rt_supports_execmem()
{
#if (defined(__APPLE__) && defined(__MACH__) && (defined(__aarch64__) || defined(_M_ARM64))) || \
        (defined(__linux__) && defined(__aarch64__))
    return true;
#else
    return false;
#endif
}


static PyObject *
paal_rt_get_build_info(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

#ifdef Py_GIL_DISABLED
    const int py_gil_disabled = 1;
#else
    const int py_gil_disabled = 0;
#endif

    return Py_BuildValue(
        "{s:s,s:s,s:O,s:s,s:s,s:O,s:s}",
        "python_version", Py_GetVersion(),
        "python_platform", Py_GetPlatform(),
        "py_gil_disabled", py_gil_disabled ? Py_True : Py_False,
        "platform", paal_rt_platform(),
        "machine", paal_rt_machine(),
        "supports_execmem", paal_rt_supports_execmem() ? Py_True : Py_False,
        "internal_api", "cpython-3.14");
}


static PyObject *
paal_rt_install(PyObject *module, PyObject *args, PyObject *kwargs)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    static char *kwlist[] = {
        const_cast<char *>("threshold"),
        nullptr,
    };
    unsigned long long threshold = 10;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "|K:install", kwlist, &threshold)) {
        return nullptr;
    }
    if (threshold == 0) {
        threshold = 1;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);

    if (state->installed) {
        if (state->interp != interp || current != paal_eval_frame) {
            PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook state is inconsistent");
            return nullptr;
        }

        Py_RETURN_NONE;
    }

    if (current != nullptr && current != _PyEval_EvalFrameDefault) {
        PyErr_SetString(PyExc_RuntimeError, "another eval-frame hook is already installed");
        return nullptr;
    }

    state->installed = 1;
    state->interp = interp;
    state->previous_eval_frame = current;
    state->threshold = static_cast<uint64_t>(threshold);

    paal_rt_lock_runtime();
    state->next_active = paal_rt_active_states;
    paal_rt_active_states = state;
    paal_rt_unlock_runtime();

    _PyInterpreterState_SetEvalFrameFunc(interp, paal_eval_frame);

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_uninstall(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!state->installed) {
        Py_RETURN_NONE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    _PyFrameEvalFunction current = _PyInterpreterState_GetEvalFrameFunc(interp);

    if (state->interp != interp || current != paal_eval_frame) {
        PyErr_SetString(PyExc_RuntimeError, "paal eval-frame hook is not currently installed");
        return nullptr;
    }

    _PyInterpreterState_SetEvalFrameFunc(
        interp,
        state->previous_eval_frame != nullptr ? state->previous_eval_frame : _PyEval_EvalFrameDefault
    );

    paal_rt_lock_runtime();
    PaalRtState **link = &paal_rt_active_states;
    while (*link != nullptr) {
        if (*link == state) {
            *link = (*link)->next_active;
            break;
        }
        link = &(*link)->next_active;
    }
    paal_rt_release_compile_queue(state);
    for (Py_ssize_t i = 0; i < state->code_states_len; i++) {
        PaalCodeState *code_state = state->code_states[i];
        if (code_state->status == PAAL_CODE_QUEUED) {
            code_state->status = PAAL_CODE_COUNTING;
        }
    }
    paal_rt_unlock_runtime();

    state->installed = 0;
    state->interp = nullptr;
    state->previous_eval_frame = nullptr;
    state->next_active = nullptr;

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_is_installed(PyObject *module, PyObject *Py_UNUSED(args))
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    if (!state->installed) {
        Py_RETURN_FALSE;
    }

    PyInterpreterState *interp = PyInterpreterState_Get();
    if (state->interp != interp) {
        Py_RETURN_FALSE;
    }

    if (_PyInterpreterState_GetEvalFrameFunc(interp) == paal_eval_frame) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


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

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_find_code_state(state, code);
    uint64_t counter = code_state != nullptr ? code_state->counter : 0;
    uint64_t native_calls = code_state != nullptr ? code_state->native_calls : 0;
    PaalCodeStatus status = code_state != nullptr ? code_state->status : PAAL_CODE_COUNTING;
    uintptr_t entry_addr = code_state != nullptr ? reinterpret_cast<uintptr_t>(code_state->entry) : 0;
    PyObject *failure_reason = code_state != nullptr && code_state->failure_reason != nullptr
        ? code_state->failure_reason
        : Py_None;
    Py_INCREF(failure_reason);
    paal_rt_unlock_runtime();

    PyObject *result = Py_BuildValue(
        "{s:K,s:K,s:K,s:O,s:s,s:O}",
        "counter", static_cast<unsigned long long>(counter),
        "native_calls", static_cast<unsigned long long>(native_calls),
        "entry", static_cast<unsigned long long>(entry_addr),
        "disabled", status == PAAL_CODE_DISABLED ? Py_True : Py_False,
        "state", paal_rt_code_status_name(status),
        "failure_reason", failure_reason
    );
    Py_DECREF(failure_reason);
    return result;
}


static PyObject *
paal_rt_get_code_info(PyObject *module, PyObject *arg)
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    if (!PyCode_Check(arg)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(arg);

    PyObject *bytecode = PyCode_GetCode(code);
    if (bytecode == nullptr) {
        return nullptr;
    }

    PyObject *varnames = PyCode_GetVarnames(code);
    if (varnames == nullptr) {
        Py_DECREF(bytecode);
        return nullptr;
    }

    PyObject *cellvars = PyCode_GetCellvars(code);
    if (cellvars == nullptr) {
        Py_DECREF(varnames);
        Py_DECREF(bytecode);
        return nullptr;
    }

    PyObject *freevars = PyCode_GetFreevars(code);
    if (freevars == nullptr) {
        Py_DECREF(cellvars);
        Py_DECREF(varnames);
        Py_DECREF(bytecode);
        return nullptr;
    }

    PyObject *result = Py_BuildValue(
        "{s:O,s:i,s:i,s:i,s:i,s:i,s:i,s:i,s:O,s:O,s:O,s:O,s:O,s:O,s:O,s:O,s:i,s:O}",
        "code", code,
        "argcount", code->co_argcount,
        "posonlyargcount", code->co_posonlyargcount,
        "kwonlyargcount", code->co_kwonlyargcount,
        "nlocals", code->co_nlocals,
        "nlocalsplus", code->co_nlocalsplus,
        "stacksize", code->co_stacksize,
        "flags", code->co_flags,
        "bytecode", bytecode,
        "consts", code->co_consts,
        "names", code->co_names,
        "varnames", varnames,
        "cellvars", cellvars,
        "freevars", freevars,
        "filename", code->co_filename,
        "qualname", code->co_qualname,
        "firstlineno", code->co_firstlineno,
        "exceptiontable", code->co_exceptiontable
    );

    Py_DECREF(freevars);
    Py_DECREF(cellvars);
    Py_DECREF(varnames);
    Py_DECREF(bytecode);
    return result;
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

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }
    code_state->status = PAAL_CODE_DISABLED;
    code_state->entry = nullptr;
    paal_rt_unlock_runtime();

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

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }

    if (code_state->status != PAAL_CODE_COUNTING) {
        paal_rt_unlock_runtime();
        Py_RETURN_FALSE;
    }

    code_state->status = PAAL_CODE_QUEUED;
    if (paal_rt_enqueue_code_locked(state, code) < 0) {
        paal_rt_unlock_runtime();
        return nullptr;
    }
    paal_rt_unlock_runtime();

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

    paal_rt_lock_runtime();
    PyCodeObject *code = paal_rt_take_compile_request_locked(state);
    paal_rt_unlock_runtime();

    if (code == nullptr) {
        Py_RETURN_NONE;
    }

    return reinterpret_cast<PyObject *>(code);
}


static PyObject *
paal_rt_mark_failed(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *code_obj;
    PyObject *reason = Py_None;
    if (!PyArg_ParseTuple(args, "O|O:mark_failed", &code_obj, &reason)) {
        return nullptr;
    }
    if (!PyCode_Check(code_obj)) {
        PyErr_SetString(PyExc_TypeError, "expected a code object");
        return nullptr;
    }

    PyCodeObject *code = reinterpret_cast<PyCodeObject *>(code_obj);

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }

    Py_INCREF(reason);
    Py_XSETREF(code_state->failure_reason, reason);
    code_state->status = PAAL_CODE_FAILED;
    code_state->entry = nullptr;
    paal_rt_unlock_runtime();

    Py_RETURN_NONE;
}


static PyObject *
paal_rt_attach_code(PyObject *module, PyObject *args)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return nullptr;
    }

    PyObject *code_obj;
    PyObject *mem_obj;
    unsigned long long entry_offset = 0;
    PyObject *metadata = Py_None;
    if (!PyArg_ParseTuple(args, "OOK|O:attach_code", &code_obj, &mem_obj, &entry_offset, &metadata)) {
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

    paal_rt_lock_runtime();
    PaalCodeState *code_state = paal_rt_get_or_create_code_state(state, code);
    if (code_state == nullptr) {
        paal_rt_unlock_runtime();
        return nullptr;
    }
    if (code_state->code_mem != nullptr) {
        paal_rt_unlock_runtime();
        PyErr_SetString(PyExc_RuntimeError, "code object already has attached native code");
        return nullptr;
    }

    Py_INCREF(mem_obj);
    Py_INCREF(metadata);
    code_state->code_mem = mem_obj;
    code_state->metadata = metadata;
    Py_CLEAR(code_state->failure_reason);
    code_state->entry = entry;
    code_state->status = PAAL_CODE_READY;
    paal_rt_unlock_runtime();

    Py_RETURN_NONE;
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

    if (disabled) {
        if (PyThread_tss_set(&paal_rt_thread_disabled_key, reinterpret_cast<void *>(1)) != 0) {
            PyErr_SetString(PyExc_RuntimeError, "failed to set paal thread disabled flag");
            return nullptr;
        }
    }
    else {
        if (PyThread_tss_set(&paal_rt_thread_disabled_key, nullptr) != 0) {
            PyErr_SetString(PyExc_RuntimeError, "failed to clear paal thread disabled flag");
            return nullptr;
        }
    }

    Py_RETURN_NONE;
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


static uint64_t
paal_helper_return_42()
{
    return 42;
}


static void
paal_helper_incref(PyObject *obj)
{
    Py_INCREF(obj);
}


static void
paal_helper_decref(PyObject *obj)
{
    Py_DECREF(obj);
}


static PyObject *
paal_helper_binary_add(PyThreadState *tstate, PyObject *lhs, PyObject *rhs)
{
    (void)tstate;
    return PyNumber_Add(lhs, rhs);
}


static PyObject *
paal_helper_load_fast_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(code->co_nlocalsplus)) {
        PyErr_SetString(PyExc_IndexError, "local index is out of range");
        return nullptr;
    }

    _PyStackRef ref = _PyFrame_GetLocalsArray(frame)[index];
    if (PyStackRef_IsNull(ref)) {
        PyErr_SetString(PyExc_UnboundLocalError, "local is unbound");
        return nullptr;
    }

    PyObject *obj = PyStackRef_AsPyObjectBorrow(ref);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_load_const_newref(PyThreadState *tstate, _PyInterpreterFrame *frame, uint32_t index)
{
    (void)tstate;

    PyCodeObject *code = _PyFrame_GetCode(frame);
    if (index >= static_cast<uint32_t>(PyTuple_GET_SIZE(code->co_consts))) {
        PyErr_SetString(PyExc_IndexError, "const index is out of range");
        return nullptr;
    }

    PyObject *obj = PyTuple_GET_ITEM(code->co_consts, index);
    return Py_NewRef(obj);
}


static PyObject *
paal_helper_code_state_matches_frame(PyThreadState *tstate, _PyInterpreterFrame *frame, void *code_state_ptr)
{
    (void)tstate;
    if (code_state_ptr == nullptr) {
        Py_RETURN_FALSE;
    }

    PaalCodeState *code_state = static_cast<PaalCodeState *>(code_state_ptr);
    if (code_state->code == _PyFrame_GetCode(frame)) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static int
paal_rt_set_helper_addr(PyObject *dict, const char *name, uintptr_t addr)
{
    PyObject *value = PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(addr));
    if (value == nullptr) {
        return -1;
    }

    int result = PyDict_SetItemString(dict, name, value);
    Py_DECREF(value);
    return result;
}


static PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args))
{
    if (paal_rt_get_state(module) == nullptr) {
        return nullptr;
    }

    PyObject *dict = PyDict_New();
    if (dict == nullptr) {
        return nullptr;
    }

    if (
        paal_rt_set_helper_addr(dict, "return_42", reinterpret_cast<uintptr_t>(paal_helper_return_42)) < 0 ||
        paal_rt_set_helper_addr(dict, "incref", reinterpret_cast<uintptr_t>(paal_helper_incref)) < 0 ||
        paal_rt_set_helper_addr(dict, "decref", reinterpret_cast<uintptr_t>(paal_helper_decref)) < 0 ||
        paal_rt_set_helper_addr(dict, "binary_add", reinterpret_cast<uintptr_t>(paal_helper_binary_add)) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "load_fast_newref",
            reinterpret_cast<uintptr_t>(paal_helper_load_fast_newref)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "load_const_newref",
            reinterpret_cast<uintptr_t>(paal_helper_load_const_newref)
        ) < 0 ||
        paal_rt_set_helper_addr(
            dict,
            "code_state_matches_frame",
            reinterpret_cast<uintptr_t>(paal_helper_code_state_matches_frame)
        ) < 0
    ) {
        Py_DECREF(dict);
        return nullptr;
    }

    return dict;
}


static PyMethodDef paal_rt_methods[] = {
    {
        "get_build_info",
        paal_rt_get_build_info,
        METH_NOARGS,
        PyDoc_STR("Return build and platform information for the paal runtime."),
    },
    {
        "install",
        _PyCFunction_CAST(paal_rt_install),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Install the paal eval-frame hook."),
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
        PyDoc_STR("Return whether the paal eval-frame hook is installed."),
    },
    {
        "get_code_state",
        paal_rt_get_code_state,
        METH_O,
        PyDoc_STR("Return paal runtime state for a code object."),
    },
    {
        "get_code_info",
        paal_rt_get_code_info,
        METH_O,
        PyDoc_STR("Return a stable code-object metadata snapshot."),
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
        "take_compile_request",
        _PyCFunction_CAST(paal_rt_take_compile_request),
        METH_VARARGS | METH_KEYWORDS,
        PyDoc_STR("Take one queued code object for compilation, or None."),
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
        "set_thread_disabled",
        paal_rt_set_thread_disabled,
        METH_O,
        PyDoc_STR("Enable or disable paal eval-frame handling for this thread."),
    },
    {
        "call_u64_func",
        paal_rt_call_u64_func,
        METH_O,
        PyDoc_STR("Call a no-argument native function returning uint64_t."),
    },
    {
        "get_helper_addrs",
        paal_rt_get_helper_addrs,
        METH_NOARGS,
        PyDoc_STR("Return runtime helper addresses for generated code."),
    },
    {nullptr, nullptr, 0, nullptr},
};


static int
paal_rt_exec(PyObject *module)
{
    PaalRtState *state = paal_rt_get_state(module);
    if (state == nullptr) {
        return -1;
    }

    state->installed = 0;
    state->interp = nullptr;
    state->previous_eval_frame = nullptr;
    state->code_states = nullptr;
    state->code_states_len = 0;
    state->code_states_cap = 0;
    state->compile_queue = nullptr;
    state->compile_queue_head = 0;
    state->compile_queue_len = 0;
    state->compile_queue_cap = 0;
    state->threshold = 10;
    state->code_memory_type = nullptr;
    state->next_active = nullptr;

    state->code_memory_type = reinterpret_cast<PyTypeObject *>(PyType_FromModuleAndSpec(
        module,
        &paal_code_memory_spec,
        nullptr
    ));
    if (state->code_memory_type == nullptr) {
        return -1;
    }

    if (
        PyModule_AddObjectRef(
            module,
            "CodeMemory",
            reinterpret_cast<PyObject *>(state->code_memory_type)
        ) < 0
    ) {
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

    for (Py_ssize_t i = 0; i < state->code_states_len; i++) {
        PaalCodeState *code_state = state->code_states[i];
        Py_VISIT(code_state->code);
        Py_VISIT(code_state->failure_reason);
        Py_VISIT(code_state->code_mem);
        Py_VISIT(code_state->metadata);
    }

    for (Py_ssize_t i = 0; i < state->compile_queue_len; i++) {
        Py_ssize_t index = state->compile_queue_head + i;
        if (index >= state->compile_queue_cap) {
            index -= state->compile_queue_cap;
        }
        Py_VISIT(state->compile_queue[index]);
    }

    Py_VISIT(state->code_memory_type);

    return 0;
}


static int
paal_rt_clear(PyObject *module)
{
    PaalRtState *state = static_cast<PaalRtState *>(PyModule_GetState(module));
    if (state == nullptr) {
        return 0;
    }

    paal_rt_lock_runtime();
    paal_rt_release_compile_queue(state);
    paal_rt_release_code_states(state);
    paal_rt_unlock_runtime();
    Py_CLEAR(state->code_memory_type);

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
    if (paal_rt_lock == nullptr) {
        paal_rt_lock = PyThread_allocate_lock();
        if (paal_rt_lock == nullptr) {
            PyErr_SetString(PyExc_RuntimeError, "failed to allocate paal runtime lock");
            return nullptr;
        }
    }
    if (!PyThread_tss_is_created(&paal_rt_thread_disabled_key)) {
        if (PyThread_tss_create(&paal_rt_thread_disabled_key) != 0) {
            PyErr_SetString(PyExc_RuntimeError, "failed to create paal thread disabled key");
            return nullptr;
        }
    }

    return PyModuleDef_Init(&paal_rt_module);
}
