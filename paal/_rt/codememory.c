#include "py.h"

#include <errno.h>
#include <fcntl.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#if defined(__APPLE__)
#include <libkern/OSCacheControl.h>
#include <pthread.h>
#endif

#if defined(__linux__)
#include <sys/syscall.h>
#endif

#include "codememory.h"
#include "reclaim.h"
#include "registry.h"
#include "vec.h"

#include "internal/pycore_lock.h"  // PyMutex_LockFlags (the code arena)
#include "internal/pycore_object.h"  // _Py_DECREF_TYPE


#ifndef MAP_ANONYMOUS
#define MAP_ANONYMOUS MAP_ANON
#endif


// === === === //


static long
os_page_size(void)
{
    long sz = sysconf(_SC_PAGESIZE);
    if (sz <= 0) {
        return 4096;
    }

    return sz;
}


static int
flush_icache(void *addr, size_t size)
{
    if (size == 0) {
        return 0;
    }

#if defined(__APPLE__)
    sys_icache_invalidate(addr, size);
#else
    char *start = (char *)addr;
    char *end = start + size;
    __builtin___clear_cache(start, end);
#endif

    return 0;
}


// === Cross-core instruction-cache serialization (Linux membarrier SYNC_CORE) ===


#if defined(__linux__) && defined(__NR_membarrier)
// Linux UAPI enum membarrier_cmd values (stable ABI since Linux 4.16; enum members are not #defined macros).
#define RT_MEMBARRIER_PRIVATE_EXPEDITED_SYNC_CORE (1 << 5)
#define RT_MEMBARRIER_REGISTER_PRIVATE_EXPEDITED_SYNC_CORE (1 << 6)
static _Atomic int membarrier_sync_core_state = 0;  // 0 = unprobed, 1 = supported, -1 = unavailable
#endif
static _Atomic uint64_t sync_core_barriers = 0;


void
code_arena_sync_core(void)
{
#if defined(__linux__) && defined(__NR_membarrier)
    int st = atomic_load_explicit(&membarrier_sync_core_state, memory_order_acquire);
    if (st == 0) {
        long rc = syscall(__NR_membarrier, RT_MEMBARRIER_REGISTER_PRIVATE_EXPEDITED_SYNC_CORE, 0, 0);
        st = (rc == 0) ? 1 : -1;
        atomic_store_explicit(&membarrier_sync_core_state, st, memory_order_release);
    }

    if (st == 1) {
        if (syscall(__NR_membarrier, RT_MEMBARRIER_PRIVATE_EXPEDITED_SYNC_CORE, 0, 0) == 0) {
            atomic_fetch_add_explicit(&sync_core_barriers, 1, memory_order_relaxed);
        }
    }
#endif
}


// === Lifetime-segregated code arena with coalescing free-list, forced writes, and macOS MAP_JIT ===
//
// Each CodePool (stubs, transient, optimized) owns its own 2 MB chunks so short-lived Tier-1 code does not pin
// long-lived Tier-2 or immortal stub chunks against returning memory to the OS.
//
// Code installation modes:
//   1. Linux x86_64/arm64 (non-ASan/TSan): chunks stay permanently PROT_READ|PROT_EXEC on 2 MB transparent huge pages;
//      code is written via /proc/self/mem forced writes at 64-byte granularity (docs/56).
//   2. macOS with MAP_JIT (non-ASan/TSan, e.g. Apple Silicon M4): chunks are mapped MAP_JIT with per-thread hardware
//      W^X (`pthread_jit_write_protect_np`) at 64-byte granularity, avoiding 16 KB/function waste and mprotect TLB
//      shootdowns.
//   3. Fallback (sanitizers, restricted /proc, unentitled macOS): page-granular runs inside 2 MB chunks with
//      mprotect(RW) during write and mprotect(RX) on make_executable().
//
// Freed slots coalesce in O(log F) via a per-chunk intrusive treap keyed by offset + per-pool power-of-two segregated
// intrusive free-bin lists (O(1) removal). Excess completely empty chunks (beyond 1 warm reserve chunk per mutable
// pool) are unmapped back to the OS immediately.

#define CODE_CHUNK ((size_t)2 << 20)
#define CODE_UNIT ((size_t)64)
#define CODE_BINS ((size_t)16)
#define WARM_RESERVE_EMPTY_CHUNKS ((size_t)1)


const char *
code_pool_name(int pool)
{
    switch (pool) {
        case CODE_POOL_STUBS:
            return "stubs";
        case CODE_POOL_TRANSIENT:
            return "transient";
        case CODE_POOL_OPTIMIZED:
        default:
            return "optimized";
    }
}


static int
parse_code_pool(PyObject *obj)
{
    if (obj == NULL || obj == Py_None) {
        return CODE_POOL_OPTIMIZED;
    }

    if (PyUnicode_Check(obj)) {
        if (PyUnicode_CompareWithASCIIString(obj, "optimized") == 0) {
            return CODE_POOL_OPTIMIZED;
        }

        if (PyUnicode_CompareWithASCIIString(obj, "transient") == 0) {
            return CODE_POOL_TRANSIENT;
        }

        if (PyUnicode_CompareWithASCIIString(obj, "stubs") == 0) {
            return CODE_POOL_STUBS;
        }

        PyErr_SetString(PyExc_ValueError, "pool must be 'stubs', 'transient', or 'optimized'");
        return -1;
    }

    if (PyLong_Check(obj)) {
        long v = PyLong_AsLong(obj);
        if (v == -1 && PyErr_Occurred()) {
            return -1;
        }

        if (v >= 0 && v < CODE_POOL_COUNT) {
            return (int)v;
        }

        PyErr_SetString(PyExc_ValueError, "pool integer out of range (0..2)");
        return -1;
    }

    PyErr_SetString(PyExc_TypeError, "pool must be a str ('stubs', 'transient', 'optimized') or int");
    return -1;
}


static inline size_t
run_size_class(size_t units)
{
    if (units <= 1) {
        return 0;
    }

    size_t cls = (sizeof(unsigned long long) * 8 - 1) - (size_t)__builtin_clzll((unsigned long long)units);
    return cls < CODE_BINS ? cls : CODE_BINS - 1;
}


typedef struct CodeChunk CodeChunk;
typedef struct FreeRun FreeRun;

struct FreeRun {
    CodeChunk *chunk;
    size_t offset;
    size_t len;
    size_t bin_cls;
    uint64_t prio;
    FreeRun *left;
    FreeRun *right;
    FreeRun *bin_prev;
    FreeRun *bin_next;
};

struct CodeChunk {
    int pool;
    bool is_map_jit;
    char *base;
    size_t unit;
    size_t chunk_units;
    size_t free_units;
    size_t high_water_units;
    FreeRun *free_root;  // treap keyed by `offset`
};

VEC_DEFINE(CodeChunkVec, CodeChunk *, code_chunk_vec)

typedef struct {
    CodeChunkVec chunks_by_base;  // sorted by `(uintptr_t)chunk->base`
    FreeRun *bins[CODE_BINS];     // intrusive doubly-linked lists per size class
    size_t empty_chunks;
    size_t unmapped_chunks;
    size_t used_bytes;
    uint64_t alloc_count;
    uint64_t free_count;
    uint64_t reuse_count;
} CodePoolState;

typedef struct {
    CodePoolState pools[CODE_POOL_COUNT];
    uint64_t rng_state;
    size_t standalone_bytes;
    size_t standalone_count;
} CodeArenaState;


static PyMutex code_arena_mutex;
static CodeArenaState *code_arena = NULL;   // never freed: code outlives everything
static _Atomic int code_forced = -1;        // -1 unprobed; 1 /proc/self/mem forced writes work; 0 no
static _Atomic int code_map_jit = -1;       // -1 unprobed; 1 macOS MAP_JIT works; 0 no
static _Atomic int code_arena_off = 0;      // forced write failed after probe: fall back to standalone mappings

#if defined(_Py_ADDRESS_SANITIZER)
static _Atomic bool poison_freed_code = true;
#else
static _Atomic bool poison_freed_code = false;
#endif
static _Atomic uint64_t poisoned_frees = 0;


static CodeArenaState *
code_arena_get_or_init_locked(void)
{
    if (code_arena == NULL) {
        code_arena = (CodeArenaState *)calloc(1, sizeof(CodeArenaState));
        if (code_arena != NULL) {
            code_arena->rng_state = UINT64_C(0x9E3779B97F4A7C15);
        }
    }

    return code_arena;
}


static inline uint64_t
arena_next_prio_locked(void)
{
    uint64_t x = code_arena->rng_state;
    x ^= x >> 12;
    x ^= x << 25;
    x ^= x >> 27;
    code_arena->rng_state = x;
    return x * UINT64_C(0x2545F4914F6CDD1D);
}


// === Intrusive treap (keyed by FreeRun::offset) & segregated free-bin lists ===


static void
treap_split(FreeRun *root, size_t key, FreeRun **lo_out, FreeRun **hi_out)
{
    FreeRun *lo = NULL;
    FreeRun *hi = NULL;
    FreeRun **lo_tail = &lo;
    FreeRun **hi_tail = &hi;

    while (root != NULL) {
        if (root->offset < key) {
            *lo_tail = root;
            lo_tail = &root->right;
            root = root->right;
        }
        else {
            *hi_tail = root;
            hi_tail = &root->left;
            root = root->left;
        }
    }

    *lo_tail = NULL;
    *hi_tail = NULL;
    *lo_out = lo;
    *hi_out = hi;
}


static FreeRun *
treap_merge(FreeRun *a, FreeRun *b)
{
    FreeRun *head = NULL;
    FreeRun **tail = &head;

    while (a != NULL && b != NULL) {
        if (a->prio > b->prio) {
            *tail = a;
            tail = &a->right;
            a = a->right;
        }
        else {
            *tail = b;
            tail = &b->left;
            b = b->left;
        }
    }

    *tail = (a != NULL) ? a : b;
    return head;
}


static void
treap_insert(FreeRun **root, FreeRun *node)
{
    node->left = NULL;
    node->right = NULL;

    FreeRun *lo = NULL;
    FreeRun *hi = NULL;
    treap_split(*root, node->offset, &lo, &hi);
    *root = treap_merge(treap_merge(lo, node), hi);
}


static FreeRun *
treap_remove(FreeRun **root, size_t offset)
{
    FreeRun **pp = root;

    while (*pp != NULL) {
        FreeRun *cur = *pp;
        if (offset < cur->offset) {
            pp = &cur->left;
        }
        else if (offset > cur->offset) {
            pp = &cur->right;
        }
        else {
            *pp = treap_merge(cur->left, cur->right);
            cur->left = NULL;
            cur->right = NULL;
            return cur;
        }
    }

    return NULL;
}


static void
treap_find_neighbors(FreeRun *root, size_t offset, FreeRun **left_out, FreeRun **right_out)
{
    FreeRun *left = NULL;
    FreeRun *right = NULL;
    FreeRun *cur = root;

    while (cur != NULL) {
        if (offset < cur->offset) {
            right = cur;
            cur = cur->left;
        }
        else {
            left = cur;
            cur = cur->right;
        }
    }

    *left_out = left;
    *right_out = right;
}


static inline void
bin_insert(CodePoolState *ps, FreeRun *run)
{
    size_t cls = run_size_class(run->len);
    run->bin_cls = cls;
    run->bin_prev = NULL;
    run->bin_next = ps->bins[cls];

    if (ps->bins[cls] != NULL) {
        ps->bins[cls]->bin_prev = run;
    }

    ps->bins[cls] = run;
}


static inline void
bin_remove(CodePoolState *ps, FreeRun *run)
{
    if (run->bin_prev != NULL) {
        run->bin_prev->bin_next = run->bin_next;
    }
    else {
        ps->bins[run->bin_cls] = run->bin_next;
    }

    if (run->bin_next != NULL) {
        run->bin_next->bin_prev = run->bin_prev;
    }

    run->bin_prev = NULL;
    run->bin_next = NULL;
}


// Sorted chunk vector helpers (by base address).
static size_t
chunks_upper_bound(const CodeChunkVec *v, uintptr_t addr)
{
    size_t lo = 0;
    size_t hi = v->len;

    while (lo < hi) {
        size_t mid = lo + (hi - lo) / 2;
        if ((uintptr_t)(v->data[mid]->base) <= addr) {
            lo = mid + 1;
        }
        else {
            hi = mid;
        }
    }

    return lo;
}


static bool
chunks_insert_sorted(CodeChunkVec *v, CodeChunk *chunk)
{
    if (!code_chunk_vec_reserve(v, v->len + 1)) {
        return false;
    }

    size_t pos = chunks_upper_bound(v, (uintptr_t)(chunk->base));
    if (pos < v->len) {
        memmove(&v->data[pos + 1], &v->data[pos], (v->len - pos) * sizeof(CodeChunk *));
    }

    v->data[pos] = chunk;
    v->len++;
    return true;
}


static void
chunks_erase_sorted(CodeChunkVec *v, CodeChunk *chunk)
{
    size_t ub = chunks_upper_bound(v, (uintptr_t)(chunk->base));
    if (ub == 0 || v->data[ub - 1] != chunk) {
        return;
    }

    size_t pos = ub - 1;
    if (pos + 1 < v->len) {
        memmove(&v->data[pos], &v->data[pos + 1], (v->len - pos - 1) * sizeof(CodeChunk *));
    }

    v->len--;
}


void
code_arena_set_poison(bool enabled)
{
    atomic_store_explicit(&poison_freed_code, enabled, memory_order_release);
}


bool
code_arena_get_poison(void)
{
    return atomic_load_explicit(&poison_freed_code, memory_order_acquire);
}


void
code_arena_after_fork_child(void)
{
    // Reset mutex state cleanly in forked child (only calling thread survives fork).
    memset(&code_arena_mutex, 0, sizeof(code_arena_mutex));
}


// === Platform-specific write & probe helpers ===


#if defined(__linux__) && (defined(__x86_64__) || defined(__aarch64__)) && \
    !defined(_Py_THREAD_SANITIZER) && !defined(_Py_ADDRESS_SANITIZER)
#define RT_CODE_FORCED_WRITES 1
#else
#define RT_CODE_FORCED_WRITES 0
#endif

#if defined(__APPLE__) && defined(MAP_JIT) && (defined(__aarch64__) || defined(__x86_64__)) && \
    !defined(_Py_THREAD_SANITIZER) && !defined(_Py_ADDRESS_SANITIZER)
#define RT_CODE_MAP_JIT 1
#else
#define RT_CODE_MAP_JIT 0
#endif


static inline void
jit_write_protect(int protect_exec)
{
#if RT_CODE_MAP_JIT
    if (pthread_jit_write_protect_supported_np()) {
        pthread_jit_write_protect_np(protect_exec);
    }
#else
    (void)protect_exec;
#endif
}


static void
fill_trap_bytes(char *dst, size_t len)
{
#if defined(__aarch64__)
    uint32_t brk = 0xD4200000u;  // brk #0
    size_t i = 0;

    for (; i + 4 <= len; i += 4) {
        memcpy(dst + i, &brk, 4);
    }

    if (i < len) {
        memset(dst + i, 0, len - i);
    }
#else
    memset(dst, 0xCC, len);  // int3 on x86_64 (and recognizable trap pattern elsewhere)
#endif
}


static bool
code_forced_write(void *addr, const void *data, size_t len)
{
    if (len == 0) {
        return true;
    }

    int fd;
    do {
        fd = open("/proc/self/mem", O_RDWR | O_CLOEXEC);
    } while (fd < 0 && errno == EINTR);
    if (fd < 0) {
        return false;
    }

    const char *src = (const char *)data;
    off_t at = (off_t)((uintptr_t)addr);
    size_t left = len;
    bool ok = true;

    while (left > 0) {
        ssize_t n = pwrite(fd, src, left, at);
        if (n <= 0) {
            if (n < 0 && errno == EINTR) {
                continue;
            }
            ok = false;
            break;
        }

        src += n;
        at += n;
        left -= (size_t)n;
    }

    (void)close(fd);
    return ok && memcmp(addr, data, len) == 0;
}


static void
poison_code_range(void *addr, size_t len, bool is_map_jit, bool is_forced)
{
    if (addr == NULL || len == 0) {
        return;
    }

    if (is_map_jit) {
        jit_write_protect(0);
        fill_trap_bytes((char *)addr, len);
        jit_write_protect(1);
        flush_icache(addr, len);
        atomic_fetch_add_explicit(&poisoned_frees, 1, memory_order_relaxed);
        return;
    }

    if (is_forced) {
        char buf[4096];
        fill_trap_bytes(buf, sizeof(buf));

        char *dst = (char *)addr;
        size_t left = len;

        while (left > 0) {
            size_t step = left < sizeof(buf) ? left : sizeof(buf);
            if (!code_forced_write(dst, buf, step)) {
                break;
            }

            dst += step;
            left -= step;
        }

        flush_icache(addr, len);
        atomic_fetch_add_explicit(&poisoned_frees, 1, memory_order_relaxed);
        return;
    }

    if (mprotect(addr, len, PROT_READ | PROT_WRITE) == 0) {
        fill_trap_bytes((char *)addr, len);
        (void)mprotect(addr, len, PROT_READ | PROT_EXEC);
        flush_icache(addr, len);
        atomic_fetch_add_explicit(&poisoned_frees, 1, memory_order_relaxed);
    }
}


#if RT_CODE_FORCED_WRITES
static bool _Py_NO_SANITIZE_FUNCTION
code_probe_call(char *at, uint32_t value)
{
#if defined(__x86_64__)
    unsigned char code[10] = {0xf3, 0x0f, 0x1e, 0xfa, 0xb8, 0, 0, 0, 0, 0xc3};  // endbr64; mov $value, %eax; ret
    memcpy(code + 5, &value, sizeof value);
#else
    uint32_t code[2] = {0x52800000u | ((value & 0xffffu) << 5), 0xd65f03c0u};    // mov w0, #value; ret
#endif

    if (!code_forced_write(at, code, sizeof code)) {
        return false;
    }

    flush_icache(at, sizeof code);
    return ((uint32_t (*)(void))((uintptr_t)at))() == value;
}
#endif


static bool
code_forced_probe(char *base, const unsigned char *nonce, size_t nonce_len)
{
#if RT_CODE_FORCED_WRITES
    unsigned char seen[64];
    if (nonce_len > sizeof seen) {
        return false;
    }

    int fd;
    do {
        fd = open("/proc/self/mem", O_RDWR | O_CLOEXEC);
    } while (fd < 0 && errno == EINTR);
    if (fd < 0) {
        return false;
    }

    ssize_t got;
    do {
        got = pread(fd, seen, nonce_len, (off_t)((uintptr_t)base));
    } while (got < 0 && errno == EINTR);
    (void)close(fd);

    if (
        got != (ssize_t)nonce_len ||
        memcmp(seen, nonce, nonce_len) != 0 ||
        memcmp(base, nonce, nonce_len) != 0
    ) {
        return false;
    }

    char *other = base + CODE_UNIT;
    return (
        code_probe_call(base, 1) &&
        code_probe_call(other, 2) &&
        code_probe_call(base, 3) &&
        code_probe_call(other, 4) &&
        code_probe_call(base, 5)
    );
#else
    (void)base;
    (void)nonce;
    (void)nonce_len;
    return false;
#endif
}


#if RT_CODE_MAP_JIT
static bool _Py_NO_SANITIZE_FUNCTION
code_map_jit_probe_chunk(char *base)
{
    uint32_t val1 = 17;
    uint32_t val2 = 42;

#if defined(__aarch64__)
    uint32_t code1[2] = {0x52800000u | ((val1 & 0xffffu) << 5), 0xd65f03c0u};
    uint32_t code2[2] = {0x52800000u | ((val2 & 0xffffu) << 5), 0xd65f03c0u};
#else
    unsigned char code1[6] = {0xb8, 0, 0, 0, 0, 0xc3};
    unsigned char code2[6] = {0xb8, 0, 0, 0, 0, 0xc3};
    memcpy(code1 + 1, &val1, sizeof val1);
    memcpy(code2 + 1, &val2, sizeof val2);
#endif

    jit_write_protect(0);
    memcpy(base, code1, sizeof code1);
    jit_write_protect(1);
    flush_icache(base, sizeof code1);
    if (((uint32_t (*)(void))((uintptr_t)base))() != val1) {
        return false;
    }

    jit_write_protect(0);
    memcpy(base + CODE_UNIT, code2, sizeof code2);
    jit_write_protect(1);
    flush_icache(base + CODE_UNIT, sizeof code2);
    if (((uint32_t (*)(void))((uintptr_t)(base + CODE_UNIT)))() != val2) {
        return false;
    }

    jit_write_protect(0);
    memset(base, 0, 2 * CODE_UNIT);
    jit_write_protect(1);
    flush_icache(base, 2 * CODE_UNIT);
    return true;
}
#endif


// Map a 2 MB chunk. On macOS with MAP_JIT available, uses MAP_JIT (64-byte packing, per-thread W^X).
// Otherwise maps 2 MB aligned to a 2 MB boundary, hints MADV_HUGEPAGE, and protects RX (probing /proc/self/mem
// forced writes on Linux). Called under code_arena_mutex.
static char *
code_chunk_map(bool *is_map_jit_out)
{
    *is_map_jit_out = false;

#if RT_CODE_MAP_JIT
    if (atomic_load_explicit(&code_map_jit, memory_order_relaxed) != 0) {
        void *raw = mmap(
            NULL,
            CODE_CHUNK,
            PROT_READ | PROT_WRITE | PROT_EXEC,
            MAP_PRIVATE | MAP_ANONYMOUS | MAP_JIT,
            -1,
            0
        );

        if (raw != MAP_FAILED) {
            char *base = (char *)raw;
            if (atomic_load_explicit(&code_map_jit, memory_order_relaxed) < 0) {
                if (code_map_jit_probe_chunk(base)) {
                    atomic_store_explicit(&code_map_jit, 1, memory_order_release);
                    atomic_store_explicit(&code_forced, 0, memory_order_release);
                    *is_map_jit_out = true;
                    return base;
                }

                munmap(base, CODE_CHUNK);
                atomic_store_explicit(&code_map_jit, 0, memory_order_release);
            }
            else {
                *is_map_jit_out = true;
                return base;
            }
        }
        else if (atomic_load_explicit(&code_map_jit, memory_order_relaxed) < 0) {
            atomic_store_explicit(&code_map_jit, 0, memory_order_release);
        }
    }
#else
    if (atomic_load_explicit(&code_map_jit, memory_order_relaxed) < 0) {
        atomic_store_explicit(&code_map_jit, 0, memory_order_release);
    }
#endif

    void *raw = mmap(NULL, 2 * CODE_CHUNK, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (raw == MAP_FAILED) {
        return NULL;
    }

    uintptr_t start = (uintptr_t)raw;
    uintptr_t aligned = (start + CODE_CHUNK - 1) & ~((uintptr_t)CODE_CHUNK - 1);
    if (aligned > start) {
        munmap(raw, aligned - start);
    }

    uintptr_t end = start + 2 * CODE_CHUNK;
    if (end > aligned + CODE_CHUNK) {
        munmap((void *)(aligned + CODE_CHUNK), end - (aligned + CODE_CHUNK));
    }

    char *base = (char *)aligned;

#ifdef MADV_HUGEPAGE
    (void)madvise(base, CODE_CHUNK, MADV_HUGEPAGE);
#endif

    base[0] = 0;

    unsigned char nonce[32];
    if (atomic_load_explicit(&code_forced, memory_order_relaxed) < 0) {
        struct timespec now = {0, 0};
        (void)clock_gettime(CLOCK_MONOTONIC, &now);

        uint64_t words[4] = {
            (uintptr_t)base ^ UINT64_C(0x9E3779B97F4A7C15),
            (uint64_t)(now.tv_nsec) * UINT64_C(0xBF58476D1CE4E5B9) + (uint64_t)(now.tv_sec),
            (uint64_t)(getpid()) * UINT64_C(0x94D049BB133111EB),
            (uintptr_t)(&now) ^ UINT64_C(0xD6E8FEB86659FD93),
        };
        memcpy(nonce, words, sizeof nonce);
        memcpy(base, nonce, sizeof nonce);
    }

    if (mprotect(base, CODE_CHUNK, PROT_READ | PROT_EXEC) != 0) {
        munmap(base, CODE_CHUNK);
        return NULL;
    }

    if (atomic_load_explicit(&code_forced, memory_order_relaxed) < 0) {
        atomic_store_explicit(
            &code_forced,
            code_forced_probe(base, nonce, sizeof nonce) ? 1 : 0,
            memory_order_release
        );
    }

    return base;
}


// === Segregated coalescing free-list operations (under code_arena_mutex) ===


static inline size_t
active_arena_unit(size_t page_size)
{
    return (
        atomic_load_explicit(&code_forced, memory_order_acquire) == 1 ||
        atomic_load_explicit(&code_map_jit, memory_order_acquire) == 1
    ) ? CODE_UNIT : page_size;
}


static CodeChunk *
pool_add_chunk_locked(CodePoolState *ps, int pool, size_t page_size)
{
    bool is_jit = false;
    char *base = code_chunk_map(&is_jit);
    if (base == NULL) {
        return NULL;
    }

    size_t unit = active_arena_unit(page_size);
    size_t chunk_units = CODE_CHUNK / unit;

    CodeChunk *chunk = (CodeChunk *)calloc(1, sizeof(CodeChunk));
    FreeRun *run = (FreeRun *)calloc(1, sizeof(FreeRun));
    if (chunk == NULL || run == NULL) {
        free(chunk);
        free(run);
        munmap(base, CODE_CHUNK);
        return NULL;
    }

    chunk->pool = pool;
    chunk->is_map_jit = is_jit;
    chunk->base = base;
    chunk->unit = unit;
    chunk->chunk_units = chunk_units;
    chunk->free_units = chunk_units;
    chunk->high_water_units = 0;

    if (!chunks_insert_sorted(&ps->chunks_by_base, chunk)) {
        free(run);
        free(chunk);
        munmap(base, CODE_CHUNK);
        return NULL;
    }

    run->chunk = chunk;
    run->offset = 0;
    run->len = chunk_units;
    run->prio = arena_next_prio_locked();

    treap_insert(&chunk->free_root, run);
    bin_insert(ps, run);
    ps->empty_chunks++;
    return chunk;
}


static void
pool_unmap_chunk_locked(CodePoolState *ps, CodeChunk *chunk)
{
    // Caller guarantees chunk->free_units == chunk->chunk_units (a single run (0, chunk_units)).
    FreeRun *sole = chunk->free_root;
    if (sole != NULL) {
        bin_remove(ps, sole);
        free(sole);
        chunk->free_root = NULL;
    }

    chunks_erase_sorted(&ps->chunks_by_base, chunk);
    ps->empty_chunks--;
    ps->unmapped_chunks++;
    munmap(chunk->base, CODE_CHUNK);
    free(chunk);
}


static void *
code_arena_alloc(
    size_t size,
    size_t page_size,
    int pool,
    size_t *rounded_out,
    int *reused_out,
    int *is_map_jit_out,
    uintptr_t *chunk_base_out
) {
    void *out = NULL;
    *reused_out = 0;
    *is_map_jit_out = 0;
    *chunk_base_out = 0;

    if (size == 0 || size > CODE_CHUNK || atomic_load_explicit(&code_arena_off, memory_order_relaxed)) {
        return NULL;
    }

    if (pool < 0 || pool >= CODE_POOL_COUNT) {
        pool = CODE_POOL_OPTIMIZED;
    }

    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    if (code_arena_get_or_init_locked() == NULL) {
        PyMutex_Unlock(&code_arena_mutex);
        return NULL;
    }

    CodePoolState *ps = &code_arena->pools[pool];

    // Probe platform install mode on the very first chunk in this process.
    if (
        atomic_load_explicit(&code_forced, memory_order_relaxed) < 0 &&
        atomic_load_explicit(&code_map_jit, memory_order_relaxed) < 0
    ) {
        if (pool_add_chunk_locked(ps, pool, page_size) == NULL) {
            PyMutex_Unlock(&code_arena_mutex);
            return NULL;
        }
    }

    size_t unit = active_arena_unit(page_size);
    size_t n = (size + unit - 1) / unit;
    if (n == 0) {
        n = 1;
    }
    *rounded_out = n * unit;

    if (n <= CODE_CHUNK / unit) {
        size_t cls0 = run_size_class(n);

        for (int pass = 0; pass < 2 && out == NULL; pass++) {
            FreeRun *chosen_run = NULL;

            // 1. Scan exact size-class bin for a tight fit (bounded scan to stay O(1) amortized).
            int scanned = 0;
            for (FreeRun *r = ps->bins[cls0]; r != NULL && scanned < 64; r = r->bin_next, scanned++) {
                if (r->len >= n) {
                    chosen_run = r;
                    break;
                }
            }

            // 2. Otherwise grab the first run in the smallest larger non-empty bin (guaranteed >= n in O(1)).
            if (chosen_run == NULL) {
                for (size_t b = cls0 + 1; b < CODE_BINS; b++) {
                    if (ps->bins[b] != NULL) {
                        chosen_run = ps->bins[b];
                        break;
                    }
                }
            }

            if (chosen_run != NULL) {
                CodeChunk *chosen = chosen_run->chunk;
                size_t chosen_off = chosen_run->offset;
                size_t chosen_len = chosen_run->len;
                bool was_empty = (chosen->free_units == chosen->chunk_units);

                bin_remove(ps, chosen_run);
                (void)treap_remove(&chosen->free_root, chosen_off);

                if (chosen_len > n) {
                    // Reuse the FreeRun node for the remaining tail (zero heap allocation).
                    chosen_run->offset = chosen_off + n;
                    chosen_run->len = chosen_len - n;
                    chosen_run->prio = arena_next_prio_locked();
                    treap_insert(&chosen->free_root, chosen_run);
                    bin_insert(ps, chosen_run);
                }
                else {
                    free(chosen_run);
                }

                if (was_empty) {
                    ps->empty_chunks--;
                }

                chosen->free_units -= n;
                int reused = (chosen_off < chosen->high_water_units) ? 1 : 0;
                if (chosen_off + n > chosen->high_water_units) {
                    chosen->high_water_units = chosen_off + n;
                }

                ps->used_bytes += n * unit;
                ps->alloc_count++;
                if (reused) {
                    ps->reuse_count++;
                }

                *reused_out = reused;
                *is_map_jit_out = chosen->is_map_jit ? 1 : 0;
                *chunk_base_out = (uintptr_t)(chosen->base);
                out = chosen->base + chosen_off * unit;
            }
            else if (pass == 0) {
                if (pool_add_chunk_locked(ps, pool, page_size) == NULL) {
                    break;
                }
            }
        }
    }

    PyMutex_Unlock(&code_arena_mutex);
    return out;
}


static void
code_arena_free(void *addr, size_t rounded, int pool)
{
    uintptr_t p = (uintptr_t)addr;

    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    if (code_arena != NULL && pool >= 0 && pool < CODE_POOL_COUNT) {
        CodePoolState *ps = &code_arena->pools[pool];
        size_t ub = chunks_upper_bound(&ps->chunks_by_base, p);

        if (ub > 0) {
            CodeChunk *chunk = ps->chunks_by_base.data[ub - 1];
            uintptr_t base_u = (uintptr_t)(chunk->base);

            if (p >= base_u && p < base_u + CODE_CHUNK) {
                size_t first = (size_t)(p - base_u) / chunk->unit;
                size_t n = rounded / chunk->unit;
                size_t merged_off = first;
                size_t merged_len = n;

                FreeRun *left = NULL;
                FreeRun *right = NULL;
                treap_find_neighbors(chunk->free_root, first, &left, &right);

                bool merge_right = (right != NULL && right->offset == merged_off + merged_len);
                bool merge_left = (left != NULL && left->offset + left->len == merged_off);

                FreeRun *node = NULL;
                if (merge_left || merge_right) {
                    if (merge_right) {
                        bin_remove(ps, right);
                        (void)treap_remove(&chunk->free_root, right->offset);
                        merged_len += right->len;
                    }

                    if (merge_left) {
                        bin_remove(ps, left);
                        (void)treap_remove(&chunk->free_root, left->offset);
                        merged_off = left->offset;
                        merged_len += left->len;
                    }

                    if (merge_left && merge_right) {
                        free(right);
                        node = left;
                    }
                    else {
                        node = merge_left ? left : right;
                    }
                }
                else {
                    node = (FreeRun *)calloc(1, sizeof(FreeRun));
                }

                if (node != NULL) {
                    node->chunk = chunk;
                    node->offset = merged_off;
                    node->len = merged_len;
                    node->prio = arena_next_prio_locked();
                    treap_insert(&chunk->free_root, node);
                    bin_insert(ps, node);
                    chunk->free_units += n;
                }

                ps->used_bytes -= rounded;
                ps->free_count++;

                if (chunk->free_units == chunk->chunk_units) {
                    ps->empty_chunks++;
                    if (pool != CODE_POOL_STUBS && ps->empty_chunks > WARM_RESERVE_EMPTY_CHUNKS) {
                        pool_unmap_chunk_locked(ps, chunk);
                    }
                }
            }
        }
    }

    PyMutex_Unlock(&code_arena_mutex);
}


size_t
code_arena_reclaim_empty_chunks(bool release_reserve)
{
    size_t unmapped = 0;

    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    if (code_arena != NULL) {
        size_t keep = release_reserve ? 0 : WARM_RESERVE_EMPTY_CHUNKS;

        for (int pool = 0; pool < CODE_POOL_COUNT; pool++) {
            if (pool == CODE_POOL_STUBS) {
                continue;
            }

            CodePoolState *ps = &code_arena->pools[pool];
            if (ps->empty_chunks <= keep) {
                continue;
            }

            // Walk backwards so removing from chunks_by_base doesn't disturb unvisited indices.
            for (size_t i = ps->chunks_by_base.len; i > 0 && ps->empty_chunks > keep; i--) {
                CodeChunk *c = ps->chunks_by_base.data[i - 1];
                if (c->free_units == c->chunk_units) {
                    pool_unmap_chunk_locked(ps, c);
                    unmapped++;
                }
            }
        }
    }

    PyMutex_Unlock(&code_arena_mutex);
    return unmapped;
}


// === Diagnostics / stats ===


static PyObject *
py_code_arena_stats(PyObject *Py_UNUSED(module), PyObject *Py_UNUSED(args))
{
    size_t total_chunks = 0;
    size_t total_used = 0;
    size_t standalone_bytes = 0;
    size_t standalone_count = 0;
    size_t unit_bytes = (size_t)(os_page_size());
    int forced = -1;
    int map_jit = -1;

    typedef struct {
        size_t chunks;
        size_t empty_chunks;
        size_t unmapped_chunks;
        size_t used_bytes;
        size_t free_bytes;
        uint64_t allocs;
        uint64_t frees;
        uint64_t reuses;
    } PoolSnap;
    PoolSnap snaps[CODE_POOL_COUNT] = {0};

    PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
    forced = atomic_load_explicit(&code_forced, memory_order_acquire);
    map_jit = atomic_load_explicit(&code_map_jit, memory_order_acquire);
    if (forced == 1 || map_jit == 1) {
        unit_bytes = CODE_UNIT;
    }

    if (code_arena != NULL) {
        standalone_bytes = code_arena->standalone_bytes;
        standalone_count = code_arena->standalone_count;

        for (int i = 0; i < CODE_POOL_COUNT; i++) {
            const CodePoolState *ps = &code_arena->pools[i];
            snaps[i].chunks = ps->chunks_by_base.len;
            snaps[i].empty_chunks = ps->empty_chunks;
            snaps[i].unmapped_chunks = ps->unmapped_chunks;
            snaps[i].used_bytes = ps->used_bytes;
            size_t cap_bytes = snaps[i].chunks * CODE_CHUNK;
            snaps[i].free_bytes = cap_bytes >= ps->used_bytes ? (cap_bytes - ps->used_bytes) : 0;
            snaps[i].allocs = ps->alloc_count;
            snaps[i].frees = ps->free_count;
            snaps[i].reuses = ps->reuse_count;
            total_chunks += snaps[i].chunks;
            total_used += ps->used_bytes;
        }
    }
    PyMutex_Unlock(&code_arena_mutex);

    PyObject *pools_dict = PyDict_New();
    if (pools_dict == NULL) {
        return NULL;
    }

    for (int i = 0; i < CODE_POOL_COUNT; i++) {
        PyObject *pd = Py_BuildValue(
            "{s:n,s:n,s:n,s:n,s:n,s:K,s:K,s:K}",
            "chunks", (Py_ssize_t)(snaps[i].chunks),
            "empty_chunks", (Py_ssize_t)(snaps[i].empty_chunks),
            "unmapped_chunks", (Py_ssize_t)(snaps[i].unmapped_chunks),
            "used_bytes", (Py_ssize_t)(snaps[i].used_bytes),
            "free_bytes", (Py_ssize_t)(snaps[i].free_bytes),
            "allocs", (unsigned long long)(snaps[i].allocs),
            "frees", (unsigned long long)(snaps[i].frees),
            "reuses", (unsigned long long)(snaps[i].reuses)
        );

        if (pd == NULL || PyDict_SetItemString(pools_dict, code_pool_name(i), pd) < 0) {
            Py_XDECREF(pd);
            Py_DECREF(pools_dict);
            return NULL;
        }

        Py_DECREF(pd);
    }

    PyObject *reclaim_dict = reclaim_build_stats_dict(
        atomic_load_explicit(&sync_core_barriers, memory_order_relaxed),
        atomic_load_explicit(&poisoned_frees, memory_order_relaxed),
        atomic_load_explicit(&poison_freed_code, memory_order_relaxed)
    );

    if (reclaim_dict == NULL) {
        Py_DECREF(pools_dict);
        return NULL;
    }

    PyObject *budget_dict = budget_build_stats_dict();
    if (budget_dict == NULL) {
        Py_DECREF(reclaim_dict);
        Py_DECREF(pools_dict);
        return NULL;
    }

    PyObject *res = Py_BuildValue(
        "{s:O,s:O,s:n,s:n,s:n,s:n,s:n,s:n,s:n,s:O,s:N,s:N,s:N}",
        "forced", forced < 0 ? Py_None : (forced ? Py_True : Py_False),
        "map_jit", map_jit < 0 ? Py_None : (map_jit ? Py_True : Py_False),
        "chunks", (Py_ssize_t)total_chunks,
        "used_bytes", (Py_ssize_t)total_used,
        "chunk_bytes", (Py_ssize_t)CODE_CHUNK,
        "unit_bytes", (Py_ssize_t)unit_bytes,
        "standalone_bytes", (Py_ssize_t)standalone_bytes,
        "standalone_count", (Py_ssize_t)standalone_count,
        "total_bytes", (Py_ssize_t)(total_used + standalone_bytes),
        "off", atomic_load_explicit(&code_arena_off, memory_order_relaxed) ? Py_True : Py_False,
        "pools", pools_dict,
        "reclamation", reclaim_dict,
        "budget", budget_dict
    );
    return res;
}

RT_METHOD(
    code_arena_stats,
    py_code_arena_stats,
    METH_NOARGS,
    PyDoc_STR("Code arena, pool, reclamation, and budget statistics.")
);


static PyObject *
py_set_poison_freed_code(PyObject *Py_UNUSED(module), PyObject *arg)
{
    int val = PyObject_IsTrue(arg);
    if (val < 0) {
        return NULL;
    }

    bool prev = code_arena_get_poison();
    code_arena_set_poison(val != 0);
    return PyBool_FromLong(prev ? 1 : 0);
}

RT_METHOD(
    set_poison_freed_code,
    py_set_poison_freed_code,
    METH_O,
    PyDoc_STR("Enable or disable trapping poison bytes (int3/brk #0) on freed CodeMemory slots; returns prior value.")
);


// === CodeMemory Python type ===


static PyObject *
code_memory_new(PyTypeObject *type, PyObject *args, PyObject *kwargs)
{
    static char *kwlist[] = {
        (char *)("size"),
        (char *)("pool"),
        NULL,
    };

    unsigned long long requested_size = 0;
    PyObject *pool_obj = Py_None;
    if (!PyArg_ParseTupleAndKeywords(args, kwargs, "K|O:CodeMemory", kwlist, &requested_size, &pool_obj)) {
        return NULL;
    }

    if (requested_size == 0) {
        PyErr_SetString(PyExc_ValueError, "CodeMemory size must be positive");
        return NULL;
    }

    int pool = parse_code_pool(pool_obj);
    if (pool < 0) {
        return NULL;
    }

    size_t page_size = (size_t)(os_page_size());
    if (requested_size > (unsigned long long)(PY_SSIZE_T_MAX) - page_size) {
        PyErr_SetString(PyExc_OverflowError, "CodeMemory size is too large");
        return NULL;
    }

    size_t size = (size_t)requested_size;
    size_t map_size = (size + page_size - 1) & ~(page_size - 1);

    void *addr = NULL;
    int in_arena = 0;
    int reused = 0;
    int is_map_jit = 0;
    uintptr_t chunk_base = 0;

    if (map_size <= CODE_CHUNK && CODE_CHUNK % page_size == 0) {
        size_t rounded = 0;
        addr = code_arena_alloc(size, page_size, pool, &rounded, &reused, &is_map_jit, &chunk_base);
        if (addr != NULL) {
            in_arena = 1;
            map_size = rounded;

            int forced_now = atomic_load_explicit(&code_forced, memory_order_acquire);
            if (!forced_now && !is_map_jit && mprotect(addr, map_size, PROT_READ | PROT_WRITE) != 0) {
                code_arena_free(addr, map_size, pool);
                return PyErr_SetFromErrno(PyExc_OSError);
            }
        }
    }

    if (addr == NULL) {
#if RT_CODE_MAP_JIT
        if (atomic_load_explicit(&code_map_jit, memory_order_acquire) == 1) {
            addr = mmap(
                NULL,
                map_size,
                PROT_READ | PROT_WRITE | PROT_EXEC,
                MAP_PRIVATE | MAP_ANONYMOUS | MAP_JIT,
                -1,
                0
            );

            if (addr != MAP_FAILED) {
                is_map_jit = 1;
            }
            else {
                addr = NULL;
            }
        }
#endif

        if (addr == NULL) {
            addr = mmap(
                NULL,
                map_size,
                PROT_READ | PROT_WRITE,
                MAP_PRIVATE | MAP_ANONYMOUS,
                -1,
                0
            );

            if (addr == MAP_FAILED) {
                return PyErr_SetFromErrno(PyExc_OSError);
            }
        }

        PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
        if (code_arena_get_or_init_locked() != NULL) {
            code_arena->standalone_bytes += map_size;
            code_arena->standalone_count++;
        }
        PyMutex_Unlock(&code_arena_mutex);
    }

    CodeMemory *self = (CodeMemory *)(type->tp_alloc(type, 0));
    if (self == NULL) {
        if (in_arena) {
            int forced_now = atomic_load_explicit(&code_forced, memory_order_acquire);
            if (!forced_now && !is_map_jit) {
                (void)mprotect(addr, map_size, PROT_READ | PROT_EXEC);
            }

            code_arena_free(addr, map_size, pool);
        }
        else {
            PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
            if (code_arena != NULL) {
                code_arena->standalone_bytes -= map_size;
                code_arena->standalone_count--;
            }
            PyMutex_Unlock(&code_arena_mutex);

            munmap(addr, map_size);
        }

        return NULL;
    }

    self->addr = addr;
    self->size = size;
    self->map_size = map_size;
    self->executable = 0;
    self->in_arena = in_arena;
    self->pool = pool;
    self->reused = reused;
    self->is_map_jit = is_map_jit;
    self->chunk_base = chunk_base;
    return (PyObject *)self;
}


static void
code_memory_dealloc(PyObject *obj)
{
    CodeMemory *self = (CodeMemory *)obj;

    if (self->addr != NULL) {
        if (self->in_arena) {
            int forced_now = atomic_load_explicit(&code_forced, memory_order_acquire);
            if (self->executable && atomic_load_explicit(&poison_freed_code, memory_order_relaxed)) {
                poison_code_range(self->addr, self->map_size, self->is_map_jit != 0, forced_now == 1);
            }
            else if (!forced_now && !self->is_map_jit) {
                (void)mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC);
            }

            code_arena_free(self->addr, self->map_size, self->pool);
        }
        else {
            PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
            if (code_arena != NULL) {
                code_arena->standalone_bytes -= self->map_size;
                code_arena->standalone_count--;
            }
            PyMutex_Unlock(&code_arena_mutex);

            munmap(self->addr, self->map_size);
        }

        self->addr = NULL;
    }

    PyTypeObject *tp = Py_TYPE(obj);
    tp->tp_free(obj);
    _Py_DECREF_TYPE(tp);
}


static PyObject *
code_memory_write(PyObject *obj, PyObject *args)
{
    CodeMemory *self = (CodeMemory *)obj;

    Py_ssize_t offset = 0;
    Py_buffer data;
    if (!PyArg_ParseTuple(args, "ny*:write", &offset, &data)) {
        return NULL;
    }

    if (self->executable) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_RuntimeError, "cannot write to executable CodeMemory");
        return NULL;
    }

    if (
        offset < 0 ||
        data.len < 0 ||
        (size_t)offset > self->size ||
        (size_t)(data.len) > self->size - (size_t)offset
    ) {
        PyBuffer_Release(&data);
        PyErr_SetString(PyExc_ValueError, "write exceeds CodeMemory bounds");
        return NULL;
    }

    if (data.len == 0) {
        PyBuffer_Release(&data);
        Py_RETURN_NONE;
    }

    if (self->is_map_jit) {
        jit_write_protect(0);
        memcpy((char *)(self->addr) + offset, data.buf, (size_t)(data.len));
        jit_write_protect(1);
        PyBuffer_Release(&data);
        Py_RETURN_NONE;
    }

    if (self->in_arena && atomic_load_explicit(&code_forced, memory_order_acquire) == 1) {
        char *dest = (char *)(self->addr) + offset;
        if (code_forced_write(dest, data.buf, (size_t)(data.len))) {
            PyBuffer_Release(&data);
            Py_RETURN_NONE;
        }

        atomic_store_explicit(&code_arena_off, 1, memory_order_relaxed);
        size_t page_size = (size_t)(os_page_size());
        size_t own_size = (self->size + page_size - 1) & ~(page_size - 1);
        void *own = mmap(NULL, own_size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        if (own == MAP_FAILED) {
            PyBuffer_Release(&data);
            return PyErr_SetFromErrno(PyExc_OSError);
        }

        memcpy(own, self->addr, self->size);
        code_arena_free(self->addr, self->map_size, self->pool);
        self->addr = own;
        self->map_size = own_size;
        self->in_arena = 0;
        self->reused = 0;
        self->chunk_base = 0;

        PyMutex_LockFlags(&code_arena_mutex, _Py_LOCK_DONT_DETACH);
        if (code_arena_get_or_init_locked() != NULL) {
            code_arena->standalone_bytes += own_size;
            code_arena->standalone_count++;
        }
        PyMutex_Unlock(&code_arena_mutex);
    }

    memcpy((char *)(self->addr) + offset, data.buf, (size_t)(data.len));
    PyBuffer_Release(&data);
    Py_RETURN_NONE;
}


static PyObject *
code_memory_make_executable(PyObject *obj, PyObject *Py_UNUSED(args))
{
    CodeMemory *self = (CodeMemory *)obj;

    if (!self->executable) {
        if (
            !(self->in_arena && atomic_load_explicit(&code_forced, memory_order_acquire) == 1) &&
            !self->is_map_jit &&
            mprotect(self->addr, self->map_size, PROT_READ | PROT_EXEC) != 0
        ) {
            return PyErr_SetFromErrno(PyExc_OSError);
        }

        if (flush_icache(self->addr, self->size) < 0) {
            return NULL;
        }

        if (self->reused) {
            code_arena_sync_core();
        }

        self->executable = 1;
    }

    Py_RETURN_NONE;
}


static PyObject *
code_memory_get_addr(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = (CodeMemory *)obj;
    return PyLong_FromUnsignedLongLong(
        (unsigned long long)((uintptr_t)(self->addr))
    );
}


static PyObject *
code_memory_get_size(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = (CodeMemory *)obj;
    return PyLong_FromSize_t(self->size);
}


static PyObject *
code_memory_get_map_size(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = (CodeMemory *)obj;
    return PyLong_FromSize_t(self->map_size);
}


static PyObject *
code_memory_get_executable(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = (CodeMemory *)obj;
    if (self->executable) {
        Py_RETURN_TRUE;
    }

    Py_RETURN_FALSE;
}


static PyObject *
code_memory_get_pool(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = (CodeMemory *)obj;
    return PyUnicode_FromString(code_pool_name(self->pool));
}


static PyObject *
code_memory_get_chunk_base(PyObject *obj, void *Py_UNUSED(closure))
{
    CodeMemory *self = (CodeMemory *)obj;
    return PyLong_FromUnsignedLongLong((unsigned long long)(self->chunk_base));
}


static PyMethodDef code_memory_methods[] = {
    {
        "write",
        code_memory_write,
        METH_VARARGS,
        PyDoc_STR("Write bytes into this code-memory allocation."),
    },
    {
        "make_executable",
        code_memory_make_executable,
        METH_NOARGS,
        PyDoc_STR("Protect this code-memory allocation as executable."),
    },
    {NULL, NULL, 0, NULL},
};


static PyGetSetDef code_memory_getsets[] = {
    {
        (char *)("addr"),
        code_memory_get_addr,
        NULL,
        (char *)("Base address as an integer."),
        NULL,
    },
    {
        (char *)("size"),
        code_memory_get_size,
        NULL,
        (char *)("Requested allocation size."),
        NULL,
    },
    {
        (char *)("map_size"),
        code_memory_get_map_size,
        NULL,
        (char *)("Rounded allocation size in the code arena or OS mapping."),
        NULL,
    },
    {
        (char *)("executable"),
        code_memory_get_executable,
        NULL,
        (char *)("Whether the allocation has been made executable."),
        NULL,
    },
    {
        (char *)("pool"),
        code_memory_get_pool,
        NULL,
        (char *)("Code pool name ('stubs', 'transient', or 'optimized')."),
        NULL,
    },
    {
        (char *)("chunk_base"),
        code_memory_get_chunk_base,
        NULL,
        (char *)("Base address of the owning arena chunk, or 0 for standalone mappings."),
        NULL,
    },
    {NULL, NULL, NULL, NULL, NULL},
};


static PyType_Slot code_memory_slots[] = {
    {
        .slot = Py_tp_new,
        .pfunc = (void *)code_memory_new,
    },
    {
        .slot = Py_tp_dealloc,
        .pfunc = (void *)code_memory_dealloc,
    },
    {
        .slot = Py_tp_methods,
        .pfunc = code_memory_methods,
    },
    {
        .slot = Py_tp_getset,
        .pfunc = code_memory_getsets,
    },
    {
        .slot = 0,
        .pfunc = NULL,
    },
};


PyType_Spec code_memory_spec = {
    .name = "paal._rt.CodeMemory",
    .basicsize = sizeof(CodeMemory),
    .itemsize = 0,
    .flags = Py_TPFLAGS_DEFAULT,
    .slots = code_memory_slots,
};
