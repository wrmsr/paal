#pragma once

#include "python.hh"

#include <cstddef>
#include <cstdint>
#ifdef _Py_ADDRESS_SANITIZER
#include <sanitizer/asan_interface.h>
#endif

#pragma GCC visibility push(hidden)

// Zero-naughty-write mmap VA Arena Cage for opt-in `@dc.arena(True)` non-GC dataclasses.
//
// Layout & safety invariants:
// - Process-wide 512 MiB (8192 x 64 KiB) 64 KiB-aligned virtual address cage reserved with `PROT_NONE` (0 RSS idle).
// - Zero writes into CPython's `PyObject` header (`ob_flags`, `ob_gc_bits`, etc. remain 100% stock).
// - Deallocation checks `(uintptr_t(p) - g_paal_arena_cage_base) < g_paal_arena_cage_size` (2 insns) and locates the
//   chunk-aligned 64-byte `PaalArenaSlab` header at `uintptr_t(p) & ~0xFFFFULL`.
// - Each slab uses biased refcounting (`local_live` non-atomic on `owner_tid` while open, merged into atomic
//   `shared_live` when sealed) and CPython 3.15t QSBR grace periods before reuse or `madvise` OS release.

static constexpr uint32_t PAAL_ARENA_SLAB_SHIFT = 16;
static constexpr size_t PAAL_ARENA_SLAB_SIZE = size_t(1) << PAAL_ARENA_SLAB_SHIFT;  // 64 KiB
static constexpr uintptr_t PAAL_ARENA_SLAB_MASK = ~static_cast<uintptr_t>(PAAL_ARENA_SLAB_SIZE - 1);
static constexpr uint32_t PAAL_ARENA_MAX_SLABS = 8192;  // 512 MiB VA cage
static constexpr size_t PAAL_ARENA_CAGE_SIZE = size_t(PAAL_ARENA_MAX_SLABS) * PAAL_ARENA_SLAB_SIZE;
static constexpr size_t PAAL_ARENA_HEADER_SIZE = 64;
static constexpr size_t PAAL_ARENA_OBJ_ALIGN = 16;
static constexpr size_t PAAL_ARENA_MAX_OBJ_SIZE = 4096;

static constexpr uint64_t PAAL_ARENA_SLAB_MAGIC = 0x5041414C41524E31ULL;  // "PAALARN1"

struct alignas(64) PaalArenaSlab {
    uint64_t magic;            // 0:  PAAL_ARENA_SLAB_MAGIC
    uintptr_t owner_tid;       // 8:  creating thread's _Py_ThreadId(), or 0 once sealed
    uint32_t local_live;       // 16: non-atomic owner-thread live count (+1 for Arena handle while open)
    uint32_t slab_idx;         // 20: slab index in [0, PAAL_ARENA_MAX_SLABS)
    int64_t shared_live;       // 24: atomic remote drops (<=0 while open) -> merged remaining count when sealed
    uint64_t qsbr_goal;        // 32: QSBR sequence target on retirement (0 = immediately reusable)
    PaalArenaSlab *next;       // 40: intrusive link (Arena slab list, TLS ready/quarantine, or global quarantine)
    uint32_t foreign_close;    // 48: atomic flag set if unclosed Arena died on a non-owner thread
    uint32_t flags;            // 52: bit 0 = sealed
    PaalArenaSlab *fc_next;    // 56: intrusive link for foreign-closed pending-seal list
};
static_assert(sizeof(PaalArenaSlab) == PAAL_ARENA_HEADER_SIZE);

struct PaalArenaObject {
    PyObject_HEAD
    char *cursor;              // 32: bump pointer (nullptr when closed or lazy-empty)
    char *limit;               // 40: end of active slab (nullptr when closed or lazy-empty)
    PaalArenaSlab *cur_slab;   // 48: active open slab (nullptr when closed or lazy-empty)
    uintptr_t owner_tid;       // 56: creating thread's _Py_ThreadId()
    PaalArenaSlab *slabs;      // 64: linked list of all open slabs owned by this Arena
    uint64_t alloc_count;      // 72: total allocations served by this Arena (bump + fallback)
    uint32_t slab_count;       // 80: total slabs acquired over this Arena's lifetime
    uint32_t open_slabs;       // 84: currently unsealed slabs held on `slabs`
    uint32_t closed;           // 88: 1 once closed
    uint32_t _pad;             // 92: alignment pad
};

extern uintptr_t g_paal_arena_cage_base;
extern size_t g_paal_arena_cage_size;

static inline bool
paal_arena_in_cage(const void *p)
{
    return (reinterpret_cast<uintptr_t>(p) - g_paal_arena_cage_base) < g_paal_arena_cage_size;
}

void paal_arena_init();
uintptr_t paal_arena_cage_base();
size_t paal_arena_cage_size();

// Called by `paal_struct_dealloc_{pod,nogc,slow}` when `paal_arena_in_cage(self)` is true.
void paal_arena_obj_dealloc_finish(void *p);

static inline void
paal_asan_poison_obj_payload(PyObject *self, PyTypeObject *tp)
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

static inline void
paal_arena_obj_dealloc_fast(void *p)
{
    PaalArenaSlab *slab = reinterpret_cast<PaalArenaSlab *>(
        reinterpret_cast<uintptr_t>(p) & PAAL_ARENA_SLAB_MASK);
    uintptr_t cur_tid = _Py_ThreadId();
    if (__atomic_load_n(&slab->owner_tid, __ATOMIC_RELAXED) == cur_tid) [[likely]] {
        uint32_t nl = slab->local_live;
        if (nl > 2) [[likely]] {
            slab->local_live = nl - 1;
            return;
        }
    }
    paal_arena_obj_dealloc_finish(p);
}

// Slow-path raw allocator called by C++ `Arena.alloc` and HIR `@mir_inline` `AllocArenaInstance` when
// `cursor + aligned_size > limit`, cross-thread, ref-tracer active, closed, or `basicsize > PAAL_ARENA_MAX_OBJ_SIZE`.
// Returns an initialized `PyObject *` (new ref, body zeroed, type incref'd) or nullptr with Python exception set.
PyObject *paal_arena_alloc_raw_slow(PaalArenaObject *arena, PyTypeObject *cls);

extern PyType_Spec paal_arena_spec;

PyObject *paal_rt_arena_cage_stats(PyObject *module, PyObject *Py_UNUSED(ignored));
PyObject *paal_rt_arena_reclaim(PyObject *module, PyObject *Py_UNUSED(ignored));
PyObject *paal_rt_arena_clear_list(PyObject *module, PyObject *arg);

#pragma GCC visibility pop
