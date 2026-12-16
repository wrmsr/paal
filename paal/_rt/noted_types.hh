#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)


// === Noted-types weakref feedback registry (docs/63) ===


void
paal_feedback_note_type_raw(PyObject *tagged);

void
paal_feedback_note_type(PyObject *tagged);

void
paal_noted_types_settle(void);

PyObject *
paal_noted_type(uintptr_t addr);

size_t
paal_noted_types_count(void);

#pragma GCC visibility pop
