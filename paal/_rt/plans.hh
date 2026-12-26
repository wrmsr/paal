#pragma once

#include "python.hh"


namespace rt {


// Per-site polymorphic LOAD_ATTR cache kinds (3-word write-once cache slots in SiteWords).
inline constexpr unsigned ATTR_INLINE = 1;
inline constexpr unsigned ATTR_SLOT = 2;
inline constexpr unsigned ATTR_DICT = 3;
inline constexpr unsigned ATTR_CLASS = 4;
inline constexpr uint64_t ATTR_CLASS_IMMORTAL_BIT = uint64_t{1} << 16;

// Populate a lock-free per-site attribute cache entry for (tp, name); returns w0 (0 if not cacheable) and writes
// optional auxiliary words into *out_w1 / *out_w2.
uint64_t
plan_attr_site(PyTypeObject *tp, PyObject *name, uint64_t *out_w1, uint64_t *out_w2);


}  // namespace rt
