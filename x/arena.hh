#pragma once

#include "python.hh"

#include <cstddef>
#include <cstdint>
#ifdef _Py_ADDRESS_SANITIZER
#include <sanitizer/asan_interface.h>
#endif

namespace rt {


// Zero-naughty-write mmap VA Arena Cage for opt-in `@dc.arena(True)` non-GC dataclasses.
//
// Layout & safety invariants:
// - Process-wide 512 MiB (8192 x 64 KiB) 64 KiB-aligned virtual address cage reserved with `PROT_NONE` (0 RSS idle).
// - Zero writes into CPython's `PyObject` header (`ob_flags`, `ob_gc_bits`, etc. remain 100% stock).
// - Deallocation checks `(uintptr_t(p) - g_arena_cage_base) < g_arena_cage_size` (2 insns) and locates the
//   chunk-aligned 64-byte `ArenaSlab` header at `uintptr_t(p) & ~0xFFFFULL`.
// - Each slab uses biased refcounting (`local_live` non-atomic on `owner_tid` while open, merged into atomic
//   `shared_live` when sealed) and CPython 3.15t QSBR grace periods before reuse or `madvise` OS release.

inline constexpr uint32_t ARENA_SLAB_SHIFT = 16;
inline constexpr size_t ARENA_SLAB_SIZE = size_t(1) << ARENA_SLAB_SHIFT;  // 64 KiB
inline constexpr uintptr_t ARENA_SLAB_MASK = ~static_cast<uintptr_t>(ARENA_SLAB_SIZE - 1);
inline constexpr uint32_t ARENA_MAX_SLABS = 8192;  // 512 MiB VA cage
inline constexpr size_t ARENA_CAGE_SIZE = size_t(ARENA_MAX_SLABS) * ARENA_SLAB_SIZE;
inline constexpr size_t ARENA_HEADER_SIZE = 64;
inline constexpr size_t ARENA_OBJ_ALIGN = 16;
inline constexpr size_t ARENA_MAX_OBJ_SIZE = 4096;

inline constexpr uint64_t ARENA_SLAB_MAGIC = 0x5041414C41524E31ULL;  // "PAALARN1"

struct alignas(64) ArenaSlab {
    uint64_t magic;            // 0:  ARENA_SLAB_MAGIC
    uintptr_t owner_tid;       // 8:  creating thread's _Py_ThreadId(), or 0 once sealed
    uint32_t local_live;       // 16: non-atomic owner-thread live count (+1 for Arena handle while open)
    uint32_t slab_idx;         // 20: slab index in [0, ARENA_MAX_SLABS)
    int64_t shared_live;       // 24: atomic remote drops (<=0 while open) -> merged remaining count when sealed
    uint64_t qsbr_goal;        // 32: QSBR sequence target on retirement (0 = immediately reusable)
    ArenaSlab *next;           // 40: intrusive link (Arena slab list, TLS ready/quarantine, or global quarantine)
    uint32_t foreign_close;    // 48: atomic flag set if unclosed Arena died on a non-owner thread
    uint32_t flags;            // 52: bit 0 = sealed
    ArenaSlab *fc_next;        // 56: intrusive link for foreign-closed pending-seal list
};
static_assert(sizeof(ArenaSlab) == ARENA_HEADER_SIZE);

struct ArenaObject {
    PyObject_HEAD
    char *cursor;              // 32: bump pointer (nullptr when closed or lazy-empty)
    char *limit;               // 40: end of active slab (nullptr when closed or lazy-empty)
    ArenaSlab *cur_slab;       // 48: active open slab (nullptr when closed or lazy-empty)
    uintptr_t owner_tid;       // 56: creating thread's _Py_ThreadId()
    ArenaSlab *slabs;          // 64: linked list of all open slabs owned by this Arena
    uint64_t alloc_count;      // 72: total allocations served by this Arena (bump + fallback)
    uint32_t slab_count;       // 80: total slabs acquired over this Arena's lifetime
    uint32_t open_slabs;       // 84: currently unsealed slabs held on `slabs`
    uint32_t closed;           // 88: 1 once closed
    uint32_t _pad;             // 92: alignment pad
};

extern uintptr_t g_arena_cage_base;
extern size_t g_arena_cage_size;

inline bool
arena_in_cage(const void *p)
{
    return (reinterpret_cast<uintptr_t>(p) - g_arena_cage_base) < g_arena_cage_size;
}

void arena_init();
uintptr_t arena_cage_base();
size_t arena_cage_size();

// Called by `struct_dealloc_{pod,nogc,slow}` when `arena_in_cage(self)` is true.
void arena_obj_dealloc_finish(void *p);

inline void
asan_poison_obj_payload(PyObject *self, PyTypeObject *tp)
{
#ifdef _Py_ADDRESS_SANITIZER
    size_t basicsize = static_cast<size_t>(tp->tp_basicsize);
    if (basicsize > sizeof(PyObject)) {
        size_t payload = ((basicsize - sizeof(PyObject)) + 7) & ~size_t(7);
        __asan_poison_memory_region(
            reinterpret_cast<char *>(self) + sizeof(PyObject),
            payload
        );
    }
#else
    (void)self;
    (void)tp;
#endif
}

inline void
arena_obj_dealloc_fast(void *p)
{
    ArenaSlab *slab = reinterpret_cast<ArenaSlab *>(
        reinterpret_cast<uintptr_t>(p) & ARENA_SLAB_MASK);
    uintptr_t cur_tid = _Py_ThreadId();
    if (__atomic_load_n(&slab->owner_tid, __ATOMIC_RELAXED) == cur_tid) [[likely]] {
        uint32_t nl = slab->local_live;
        if (nl > 2) [[likely]] {
            slab->local_live = nl - 1;
            return;
        }
    }
    arena_obj_dealloc_finish(p);
}

// Slow-path raw allocator called by C++ `Arena.alloc` and HIR `@mir_inline` `AllocArenaInstance` when
// `cursor + aligned_size > limit`, cross-thread, ref-tracer active, closed, or `basicsize > ARENA_MAX_OBJ_SIZE`.
// Returns an initialized `PyObject *` (new ref, body zeroed, type incref'd) or nullptr with Python exception set.
PyObject *arena_alloc_raw_slow(ArenaObject *arena, PyTypeObject *cls);

extern PyType_Spec arena_spec;


}  // namespace rt
