#pragma once

#include "python.hh"

#include <cstdint>

#pragma GCC visibility push(hidden)

int paal_structs_init();
PyObject *paal_rt_make_struct_type(PyObject *module, PyObject *args, PyObject *kwargs);
PyObject *paal_rt_is_pod_struct_type(PyObject *module, PyObject *arg);
PyObject *paal_rt_is_arena_struct_type(PyObject *module, PyObject *arg);
bool paal_struct_is_arena_type(PyTypeObject *tp);
uintptr_t paal_struct_dealloc_pod_addr();
destructor paal_struct_pod_dealloc_fn();
destructor paal_struct_nogc_dealloc_fn();
void paal_struct_clear_nogc_slots(PyObject *self, PyTypeObject *tp);

#pragma GCC visibility pop
