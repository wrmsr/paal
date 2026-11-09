#pragma once

#include "python.hh"


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args));

// object.__setattr__'s hackcheck passes plainly for instances of `tp` (docs/45); false before the helper table is
// first fetched (its probe unread)
bool
paal_object_setattr_plain(PyTypeObject *tp);
