#pragma once

#define Py_BUILD_CORE_MODULE
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include <assert.h>
#include <stdalign.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// The one CPython paal targets: the free-threaded build of exactly this release (docs/35). The runtime and the
// generated code lean on internal structs whose layout is only promised for one release, so building against anything
// else is an error here. Bumping the pin starts with these two lines; tests/test_pin.py checks that everything else
// that names the version (pyproject, the cpython submodule, pyops' DSL copies, the wheel Dockerfile) agrees.
#define RT_PY_VERSION "3.15.3"
#define RT_PY_VERSION_HEX 0x030F03F0  // PY_VERSION_HEX of RT_PY_VERSION, final release

#ifndef Py_GIL_DISABLED
#error "paal requires the free-threaded build of CPython (python3.15t) - the GIL build is not supported"
#endif

_Static_assert(
    PY_VERSION_HEX == RT_PY_VERSION_HEX,
    "paal is pinned to exactly CPython " RT_PY_VERSION " (free-threaded) - see RT_PY_VERSION in paal/_rt/python.h"
);

#define RT_FIELD_SIZE(T, field) sizeof(((T *)0)->field)

#include "internal/pycore_genobject.h"
#include "opcode_ids.h"
#include "internal/pycore_interpframe.h"
