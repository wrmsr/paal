#pragma once

#include "python.hh"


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


PaalRtState *
paal_rt_get_state(PyObject *module);
