#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)  // (the extension's own: direct calls between its translation units, docs/56)


PyObject *
paal_rt_get_helper_addrs(PyObject *module, PyObject *Py_UNUSED(args));

// object.__setattr__'s hackcheck passes plainly for instances of `tp` (docs/45); false before the helper table is
// first fetched (its probe unread)
bool
paal_object_setattr_plain(PyTypeObject *tp);

// The generic-op census (docs/54, `PAAL_DIAG=generic_ops`): {(code, offset): times the generic lowering ran there}, a
// copy; `reset` clears the counts.
PyObject *
paal_helpers_generic_ops(int reset);

// isinstance's negative-answer table (docs/50, 55): is this type, at its current version, remembered in it?
bool
paal_plain_class_cached(PyTypeObject *tp);
// Watched global cells (docs/55): a zeroed block of cell words owned by one compile's metadata, released (out of the
// watch registry, then freed) by its owner; and whether this interpreter can watch globals at all.
uintptr_t
paal_global_cells_alloc(size_t nbytes);

void
paal_global_cells_release(uintptr_t addr, size_t nbytes);

bool
paal_global_watch_available(void);

#pragma GCC visibility pop
