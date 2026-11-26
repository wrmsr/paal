#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)  // (the extension's own: direct calls between its translation units, docs/56)


// === Helper address table ===

PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args));


// === Attribute / ABC / global-cell runtime support ===

// object.__setattr__'s hackcheck passes plainly for instances of `tp` (docs/45); false before the helper table is
// first fetched (its probe unread).
bool
paal_object_setattr_plain(PyTypeObject *tp);

// isinstance against an ABC, remembered (docs/60). Setup, once: abc.ABCMeta at the version its checks are the
// standard library's, _abc._abc_instancecheck, and the _abc module with what it reports of itself - the type of an
// `_abc_impl` and its cache token - against which the address of its invalidation counter is checked.
bool
paal_abc_setup(
    PyTypeObject *meta,
    unsigned int version,
    PyObject *check,
    PyObject *abc_module,
    PyTypeObject *data_type,
    uint64_t token
);

// Watched global cells (docs/55): a zeroed block of cell words owned by one compile's metadata, released (out of the
// watch registry, then freed) by its owner; and whether this interpreter can watch globals at all.
uintptr_t
paal_global_cells_alloc(size_t nbytes);

void
paal_global_cells_release(uintptr_t addr, size_t nbytes);

bool
paal_global_watch_available(void);


// === Noted-types registry (docs/63) ===

void
paal_feedback_note_type(PyObject *tagged);

void
paal_noted_types_settle(void);

PyObject *
paal_noted_type(uintptr_t addr);

size_t
paal_noted_types_count(void);


// === General call fallbacks & argument binding (shared with rt.cc's direct-entry call paths) ===

static constexpr int PAAL_MAX_BOUND = 32;

bool
paal_bind_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    _PyStackRef *args,
    int npos,
    PyObject *kwnames,
    _PyStackRef *bound,
    bool *from_default_out);

PyObject *
paal_helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_helpers_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);

#pragma GCC visibility pop
