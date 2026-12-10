#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)

extern PyType_Spec paal_raw_words_spec;
extern PyType_Spec paal_profile_store_spec;

PyObject *
paal_rt_atomic_read_u64(PyObject *module, PyObject *arg);

PyObject *
paal_rt_atomic_write_u64(PyObject *module, PyObject *const *args, Py_ssize_t nargs);

#pragma GCC visibility pop
