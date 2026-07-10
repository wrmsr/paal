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
    PyCodeObject *code;        // borrowed (this state hangs off the code's co_extra slot, freed with it)
    uint64_t counter;
    PaalCodeStatus status;
    PyObject *failure_reason;
    void *entry;
    PyObject *code_mem;
    PyObject *metadata;
    uint64_t native_calls;
    uint64_t generation;       // the install session this state belongs to; a stale generation is reset on next access
    uint64_t tier_up_at;       // if nonzero, re-queue for a specialized recompile once native_calls reaches this
    PyObject *retired_code_mem; // the pre-tier-up CodeMemory, retained (not freed) so a concurrent call can't run freed code
    PyObject *retired_metadata; // the pre-tier-up metadata, retained so the retired code's baked feedback buffer stays live
} PaalCodeState;


typedef struct PaalRtState {
    int installed;

    PyInterpreterState *interp;

    _PyFrameEvalFunction previous_eval_frame;

    // Per-code state lives in each code object's co_extra slot (O(1) lookup, freed with the code - no leak), keyed off
    // this session's generation so a re-install re-compiles rather than reusing a prior session's state.
    uint64_t generation;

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
