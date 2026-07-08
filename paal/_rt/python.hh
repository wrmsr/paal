#pragma once

#define Py_BUILD_CORE_MODULE
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <opcode.h>
#include "internal/pycore_ceval.h"
#include "internal/pycore_interpframe.h"
#ifdef Py_GIL_DISABLED
#include "internal/pycore_qsbr.h"
#include "internal/pycore_tstate.h"
#endif
