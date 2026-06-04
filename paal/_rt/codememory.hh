#pragma once

#include "python.hh"


typedef struct {
    PyObject_HEAD
    void *addr;
    size_t size;
    size_t map_size;
    int executable;
} PaalCodeMemory;


extern PyType_Spec paal_code_memory_spec;
