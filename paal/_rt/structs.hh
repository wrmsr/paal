#pragma once

#include "python.hh"

#include <cstdint>

#pragma GCC visibility push(hidden)

PyObject *paal_rt_make_struct_type(PyObject *module, PyObject *args, PyObject *kwargs);
PyObject *paal_rt_is_pod_struct_type(PyObject *module, PyObject *arg);
uintptr_t paal_struct_dealloc_pod_addr();

#pragma GCC visibility pop
