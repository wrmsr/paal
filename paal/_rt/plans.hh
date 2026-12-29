#pragma once

#include "python.hh"


namespace rt {


// Per-site polymorphic LOAD_ATTR / getattr / object.__getattribute__ cache kinds (write-once cache slots in SiteWords).
inline constexpr unsigned ATTR_INLINE = 1;
inline constexpr unsigned ATTR_SLOT = 2;
inline constexpr unsigned ATTR_DICT = 3;
inline constexpr unsigned ATTR_CLASS = 4;
inline constexpr unsigned ATTR_ABSENT = 5;
inline constexpr uint64_t ATTR_CLASS_IMMORTAL_BIT = uint64_t{1} << 16;
inline constexpr uint64_t ATTR_ABSENT_LAZY_DICT_BIT = uint64_t{1} << 16;

// Flags for `plan_attr_site_ex`.
inline constexpr unsigned PLAN_ATTR_ALLOW_ABSENT = 1u << 0;
inline constexpr unsigned PLAN_ATTR_DIRECT_GENERIC = 1u << 1;
inline constexpr unsigned PLAN_ATTR_REQUIRE_IMMORTAL_NAME = 1u << 2;

// Initialize one-time cached CPython descriptor/slot pointers used by attribute planners.
void
init_plans(void);

// Populate a lock-free per-site attribute cache entry for (tp, name) under `flags`; returns w0 (0 if not cacheable)
// and writes optional auxiliary words into *out_w1 / *out_w2.
uint64_t
plan_attr_site_ex(PyTypeObject *tp, PyObject *name, unsigned flags, uint64_t *out_w1, uint64_t *out_w2);

// Populate a lock-free per-site attribute cache entry for (tp, name); returns w0 (0 if not cacheable) and writes
// optional auxiliary words into *out_w1 / *out_w2.
uint64_t
plan_attr_site(PyTypeObject *tp, PyObject *name, uint64_t *out_w1, uint64_t *out_w2);


}  // namespace rt
