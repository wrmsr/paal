#pragma once

#include <stddef.h>
#include <stdint.h>

#include "python.hh"


namespace rt {


// Lifetime-segregated executable code pools (HotSpot JEP 197 / HHVM style):
//   STUBS:     process-lifetime shared stubs (`llpy`, `entries`, `rote/stubs`), never freed.
//   TRANSIENT: short-lived profiling/baseline compiles (`hir_first`, `rote`); chunks empty cleanly once promoted.
//   OPTIMIZED: long-lived optimizing compiles (`hir`, Vault-loaded artifacts, default for CodeMemory(size)).
enum CodePool : int {
    CODE_POOL_STUBS = 0,
    CODE_POOL_TRANSIENT = 1,
    CODE_POOL_OPTIMIZED = 2,
    CODE_POOL_COUNT = 3,
};


struct CodeMemory {
    PyObject_HEAD
    void *addr;
    size_t size;
    size_t map_size;
    int executable;
    int in_arena;    // part of a code-arena chunk (docs/56), not a mapping of its own; map_size is its rounded size
    int pool;        // CodePool (0=stubs, 1=transient, 2=optimized)
    int reused;      // 1 if slot came from previously-allocated VA space (triggers SYNC_CORE barrier on make_executable)
    int is_map_jit;  // 1 if chunk/mapping uses macOS MAP_JIT + pthread_jit_write_protect_np
    uintptr_t chunk_base;  // base address of owning CodeChunk when in_arena != 0, else 0
};


const char *
code_pool_name(int pool);

void
code_arena_sync_core();

size_t
code_arena_reclaim_empty_chunks(bool release_reserve = false);

void
code_arena_set_poison(bool enabled);

bool
code_arena_get_poison();

void
code_arena_after_fork_child();

extern PyType_Spec code_memory_spec;


}  // namespace rt
