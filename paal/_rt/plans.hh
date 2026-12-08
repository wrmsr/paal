#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)


// Per-site polymorphic LOAD_ATTR cache kinds (packed into a single 64-bit word with tp_version_tag; zero PyObject*).
static constexpr unsigned PAAL_ATTR_INLINE = 1;
static constexpr unsigned PAAL_ATTR_SLOT = 2;

// Populate a lock-free single-word per-site attribute cache entry for (tp, name); returns 0 if not cacheable.
uint64_t
paal_plan_attr_site(PyTypeObject *tp, PyObject *name);

// Type/code introspection and compile-time fast-path planners (exposed on paal._rt).
PyObject *paal_rt_has_generic_getattr(PyObject *module, PyObject *arg);
PyObject *paal_rt_type_version(PyObject *module, PyObject *arg);
PyObject *paal_rt_type_keys_overflowed(PyObject *module, PyObject *arg);
PyObject *paal_rt_type_inline_keys(PyObject *module, PyObject *arg);
PyObject *paal_rt_code_version(PyObject *module, PyObject *arg);

PyObject *paal_rt_plan_instance_attr(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_class_attr(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_class_value(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_instance_method(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_slot_attr(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_member_attr(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_getset_attr(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_tuple_field(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_own_value(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_store_attr(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_field_store(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_member_store(PyObject *module, PyObject *args);
PyObject *paal_rt_plan_ctor_alloc(PyObject *module, PyObject *arg);
PyObject *paal_rt_plan_list_subclass_alloc(PyObject *module, PyObject *arg);
PyObject *paal_rt_immutable_vectorcall(PyObject *module, PyObject *arg);

#pragma GCC visibility pop
