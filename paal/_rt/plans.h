#pragma once

#include "py.h"


// === === === //


// Per-site polymorphic LOAD_ATTR / getattr / object.__getattribute__ cache kinds (write-once cache slots in SiteWords).
#define ATTR_INLINE 1u
#define ATTR_SLOT 2u
#define ATTR_DICT 3u
#define ATTR_CLASS 4u
#define ATTR_ABSENT 5u
#define ATTR_CLASS_IMMORTAL_BIT (UINT64_C(1) << 16)
#define ATTR_ABSENT_LAZY_DICT_BIT (UINT64_C(1) << 16)

// Flags for `plan_attr_site_ex`.
#define PLAN_ATTR_ALLOW_ABSENT (1u << 0)
#define PLAN_ATTR_DIRECT_GENERIC (1u << 1)
#define PLAN_ATTR_REQUIRE_IMMORTAL_NAME (1u << 2)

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
