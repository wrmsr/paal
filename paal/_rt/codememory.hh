#pragma once

#include "python.hh"

namespace rt {


struct CodeMemory {
    PyObject_HEAD
    void *addr;
    size_t size;
    size_t map_size;
    int executable;
    int in_arena;  // part of a code-arena chunk (docs/56), not a mapping of its own; map_size its rounded size
};

extern PyType_Spec code_memory_spec;


}  // namespace rt
