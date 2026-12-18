#pragma once

#include "python.hh"

#include <cstdint>

namespace rt {


bool struct_is_arena_type(PyTypeObject *tp);
uintptr_t struct_dealloc_pod_addr();
destructor struct_pod_dealloc_fn();
destructor struct_nogc_dealloc_fn();
void struct_clear_nogc_slots(PyObject *self, PyTypeObject *tp);


}  // namespace rt
