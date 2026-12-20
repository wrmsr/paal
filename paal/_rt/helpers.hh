#pragma once

#include "python.hh"


namespace rt {


// === object.__setattr__ probe ===


// object.__setattr__'s hackcheck passes plainly for instances of `tp` (docs/45); false before the helper table is
// first fetched (its probe unread).
bool
object_setattr_plain(PyTypeObject *tp);


// === General call fallbacks & argument binding (shared with calls.cc's direct-entry call paths) ===


inline constexpr int MAX_BOUND = 32;

bool
bind_args(
    PyFunctionObject *func,
    PyCodeObject *code,
    _PyStackRef *args,
    int npos,
    PyObject *kwnames,
    _PyStackRef *bound,
    bool *from_default_out
);

PyObject *
helpers_call_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
helpers_call_kw_py(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window, int oparg);

PyObject *
helpers_call_ex(PyThreadState *tstate, _PyInterpreterFrame *caller, _PyStackRef *window);


}  // namespace rt
