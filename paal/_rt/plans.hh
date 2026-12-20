#pragma once

#include "python.hh"


namespace rt {


// Per-site polymorphic LOAD_ATTR cache kinds (packed into a single 64-bit word with tp_version_tag; zero PyObject*).
inline constexpr unsigned ATTR_INLINE = 1;
inline constexpr unsigned ATTR_SLOT = 2;

// Populate a lock-free single-word per-site attribute cache entry for (tp, name); returns 0 if not cacheable.
uint64_t
plan_attr_site(PyTypeObject *tp, PyObject *name);


}  // namespace rt
