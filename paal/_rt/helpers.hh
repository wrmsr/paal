#pragma once

#include "noted_types.hh"
#include "python.hh"
#include "watches.hh"

#pragma GCC visibility push(hidden)  // (the extension's own: direct calls between its translation units, docs/56)


// === Helper address table ===


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args));


// === object.__setattr__ probe ===


// object.__setattr__'s hackcheck passes plainly for instances of `tp` (docs/45); false before the helper table is
// first fetched (its probe unread).
bool
paal_object_setattr_plain(PyTypeObject *tp);


// === General call fallbacks & argument binding (shared with calls.cc's direct-entry call paths) ===


static constexpr int PAAL_MAX_BOUND = 32;

bool
paal_bind_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    _PyStackRef *args,
    int npos,
    PyObject *kwnames,
    _PyStackRef *bound,
    bool *from_default_out
);

PyObject *
paal_helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_helpers_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
paal_helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);

#pragma GCC visibility pop
