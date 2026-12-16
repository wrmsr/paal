#pragma once

// Compile-time CPython ABI layout tables, build metadata, code snapshots, and frame-stack inspection exposed on
// `paal._rt`. Every struct offset and constant is derived via offsetof/sizeof against the pinned 3.15 headers.

#include "python.hh"

#pragma GCC visibility push(hidden)

PyObject *
paal_rt_get_build_info(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_tsan_addrs(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_asan_addrs(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_long_layout(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_float_layout(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_yield_tags(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_deopt_sentinel(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_type_layout(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_object_layout(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_ll_layout(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_rote_layout(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_entry_layout(PyObject *module, PyObject *Py_UNUSED(args));

PyObject *
paal_rt_get_code_bytes(PyObject *module, PyObject *arg);

PyObject *
paal_rt_get_bytecode_copies(PyObject *module, PyObject *const *args, Py_ssize_t nargs);

PyObject *
paal_rt_get_code_info(PyObject *module, PyObject *arg);

PyObject *
paal_rt_get_frame_stack(PyObject *module, PyObject *arg);

#pragma GCC visibility pop
