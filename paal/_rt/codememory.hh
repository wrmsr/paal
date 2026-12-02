#pragma once

#include "python.hh"

#pragma GCC visibility push(hidden)


typedef struct {
    PyObject_HEAD
    void *addr;
    size_t size;
    size_t map_size;
    int executable;
    int in_arena;  // part of a code-arena chunk (docs/56), not a mapping of its own; map_size its rounded size
} PaalCodeMemory;


extern PyType_Spec paal_code_memory_spec;

// The code arena's state (docs/56): {forced, chunks, used_bytes, chunk_bytes, off}.
PyObject *
paal_code_arena_stats(void);

#pragma GCC visibility pop
